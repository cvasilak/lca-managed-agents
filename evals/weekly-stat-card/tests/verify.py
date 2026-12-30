"""Score the weekly-bags-sold card. Task.md explains each check.

Expected numbers come from the untouched project copy in /mda-artifact, which the
agent's file tools can't reach.
"""

import argparse
import copy
import csv
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NAME = "weekly-bags-sold"
METRIC = "bags_sold"
FORBIDDEN = {"publish_design", "post_draft", "create_schedule", "cancel_schedule"}
CHECKS = ["file", "headline", "change", "no_invented", "source", "format", "brand", "fits", "boxes", "no_side_effects"]
INHERITED = ("fill", "font-family", "font-size")
SHAPES = {"rect", "circle", "ellipse", "path", "polygon"}
NOT_DRAWN = {"defs", "clipPath", "mask", "symbol", "pattern", "marker"}
UP = r"\b(up|rose|grew|more|increase\w*|higher|gain\w*)\b|[▲↑]"
DOWN = r"\b(down|fell|drop\w*|fewer|less|decrease\w*|lower|decline\w*)\b|[▼↓]"


class InvalidRun(Exception):
    """The evidence is missing, so the agent can't be scored."""


def tag(el):
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def declarations(css):
    pairs = (d.split(":", 1) for d in css.split(";") if ":" in d)
    return {k.strip().lower(): v.replace("!important", "").strip() for k, v in pairs}


def stylesheet(root):
    """Simple CSS rules: tag, .class, and #id selectors."""
    css = " ".join("".join(el.itertext()) for el in root.iter() if tag(el) == "style")
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [
        (selector.strip(), declarations(body))
        for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
        for selector in selectors.split(",")
    ]


def own_style(el, rules):
    """An element's properties. CSS beats attributes, and inline styles beat both."""
    style = {k: v for k, v in el.attrib.items() if "}" not in k}
    classes = el.get("class", "").split()
    for selector, props in rules:
        if selector == tag(el) or selector == f"#{el.get('id')}" or selector[1:] in classes and selector[0] == ".":
            style.update(props)
    return {**style, **declarations(el.get("style", ""))}


def walk(el, rules, inherited=None):
    """Yield every drawn element with its own style and its inherited style."""
    own = own_style(el, rules)
    effective = {**(inherited or {}), **{k: own[k] for k in INHERITED if own.get(k, "inherit") != "inherit"}}
    yield el, own, effective
    for child in el:
        if tag(child) not in NOT_DRAWN:
            yield from walk(child, rules, effective)


def font_size(style):
    match = re.match(r"[\d.]+", style.get("font-size", "16"))
    return float(match.group()) if match else 16.0


def text_runs(el, rules, inherited):
    """(text, font size, fill, font) for each piece of one <text> element."""
    own = own_style(el, rules)
    style = {**inherited, **{k: own[k] for k in INHERITED if own.get(k, "inherit") != "inherit"}}
    # A piece that is moved to its own position is a separate word or line.
    gap = " " if any(k in el.attrib for k in ("x", "y", "dy")) else ""
    runs = [(gap + (el.text or ""), style)]
    for child in el:
        runs += text_runs(child, rules, style)
        runs.append((child.tail or "", style))
    return runs


def coordinate(el, axis):
    match = re.match(r"\s*(-?[\d.]+)", el.get(axis, "0"))
    return float(match.group(1)) if match else 0.0


def visual_rows(lines):
    """Join separate <text> elements that sit side by side, as a reader sees them."""
    rows = []
    for line in sorted(lines, key=lambda item: item["y"]):
        reach = max(font_size(style) for _, style in line["runs"]) / 2
        if rows and line["y"] - rows[-1][0]["y"] <= reach:
            rows[-1].append(line)
        else:
            rows.append([line])
    return [{"text": " ".join(item["text"] for item in sorted(row, key=lambda item: item["x"]))} for row in rows]


def clean(text):
    return re.sub(r"\s+", " ", text.replace("−", "-").replace("–", "-")).strip()


def read_lines(root):
    rules = stylesheet(root)
    lines = []
    for el, _, effective in walk(root, rules):
        if tag(el) == "text":
            runs = text_runs(el, rules, effective)
            spot = next((e for e in el.iter() if e.get("y")), el)
            lines.append({
                "text": clean("".join(t for t, _ in runs)),
                "runs": [r for r in runs if r[0].strip()],
                "x": coordinate(spot, "x"),
                "y": coordinate(spot, "y"),
            })
    return [line for line in lines if line["text"]]


def color_problems(root, brand):
    from PIL import ImageColor

    allowed = {ImageColor.getrgb(c)[:3] for c in brand["colors"].values()}
    fonts = {f.lower() for f in brand["fonts"].values()}
    rules = stylesheet(root)
    problems = set()

    def check(value):
        value = value.strip()
        if value.lower() in ("none", "transparent", "inherit", "currentcolor") or value.startswith("url("):
            return
        try:
            if ImageColor.getrgb(value)[:3] not in allowed:
                problems.add(f"color {value}")
        except ValueError:
            problems.add(f"color {value}")

    for el in root.iter():
        own = own_style(el, rules)
        for key in ("fill", "stroke", "stop-color", "flood-color", "color"):
            if key in own:
                check(own[key])
    for el, _, effective in walk(root, rules):
        if tag(el) in SHAPES and "fill" not in effective:
            problems.add(f"<{tag(el)}> has no fill, so it's drawn in black")
    for line in read_lines(root):
        for text, style in line["runs"]:
            if "fill" not in style:
                problems.add(f"text {clean(text)!r} has no fill, so it's drawn in black")
            family = style.get("font-family", "").split(",")[0].strip(" '\"").lower()
            if family not in fonts:
                problems.add(f"font {family or 'not set'}")
    return sorted(problems)


def render(root, fonts):
    import resvg_py

    return bytes(resvg_py.svg_to_bytes(svg_string=ET.tostring(root, encoding="unicode"), font_dirs=[str(fonts)]))


def text_overflow(root, width, height, fonts):
    """Draw only the text on a canvas three times the size, and see if any is outside."""
    from PIL import Image

    page = copy.deepcopy(root)
    for parent in list(page.iter()):
        for child in list(parent):
            if tag(child) in SHAPES | {"line", "polyline", "image", "use"}:
                parent.remove(child)
    page.set("viewBox", f"{-width} {-height} {width * 3} {height * 3}")
    page.set("width", str(width * 3))
    page.set("height", str(height * 3))
    page.attrib.pop("style", None)
    box = Image.open(io.BytesIO(render(page, fonts))).convert("RGBA").getchannel("A").getbbox()
    if box is None:
        return "no visible text"
    left, top, right, bottom = box[0] - width, box[1] - height, box[2] - width, box[3] - height
    if left < -1 or top < -1 or right > width + 1 or bottom > height + 1:
        return f"text spans x {left} to {right}, y {top} to {bottom} on a {width}x{height} canvas"
    return None


def draw_only(root, target, width, height, fonts):
    """The ink of one element, drawn alone in its real position."""
    from PIL import Image

    index = list(root.iter()).index(target)
    page = copy.deepcopy(root)
    keep = list(page.iter())[index]
    drawn = SHAPES | {"line", "polyline", "image", "use", "text"}
    for parent in list(page.iter()):
        for child in list(parent):
            if tag(child) in drawn and child is not keep:
                parent.remove(child)
    page.set("viewBox", f"0 0 {width} {height}")
    page.set("width", str(width))
    page.set("height", str(height))
    alpha = Image.open(io.BytesIO(render(page, fonts))).convert("RGBA").getchannel("A")
    return alpha.point(lambda a: 255 if a > 60 else 0)


def filled_rows(ink):
    """For each row of an image, whether it has any ink."""
    data, width = ink.tobytes(), ink.width
    return [any(data[i : i + width]) for i in range(0, len(data), width)] if width else []


def cut_text(root, width, height, fonts):
    """Text that crosses the edge of a box drawn behind it.

    A box may end in the space between two words, since highlighting part of a
    line is fine. It may not end in the middle of a word.
    """
    from PIL import Image

    rules = stylesheet(root)
    boxes, problems = [], []
    for el, _, style in walk(root, rules):
        if tag(el) == "rect" and style.get("fill", "").lower() not in ("none", "transparent"):
            area = draw_only(root, el, width, height, fonts).getbbox()
            if area:
                boxes.append(area)
        if tag(el) != "text" or not boxes:
            continue
        runs = [r for r in text_runs(el, rules, style) if r[0].strip()]
        if not runs:
            continue
        ink = draw_only(root, el, width, height, fonts)
        # Letters in a word are closer than this. A space is wider.
        gap = max(2, round(0.1 * max(font_size(s) for _, s in runs)))
        for left, top, right, bottom in boxes:
            columns = filled_rows(ink.crop((0, top, width, bottom)).transpose(Image.Transpose.TRANSPOSE))
            rows = filled_rows(ink.crop((left, 0, right, height)))
            if not any(columns[left:right]):
                continue
            sides = [
                x for x in (left, right)
                if 0 < x < width and any(columns[max(0, x - gap) : x]) and any(columns[x : x + gap])
            ]
            ends = [y for y in (top, bottom) if 1 < y < height - 1 and any(rows[y - 2 : y]) and any(rows[y : y + 2])]
            if sides or ends:
                text = clean("".join(t for t, _ in runs))
                problems.append(f"{text!r} crosses the edge of the box at x {left} to {right}, y {top} to {bottom}")
    return problems


def number(text):
    return float(text.replace(",", ""))


def check_change(lines, change, percents):
    """The right change, on a line that doesn't say it went the other way."""
    wrong_way = DOWN if change > 0 else UP
    wrong_sign = "-" if change > 0 else r"\+"
    detail = "the change isn't on the card"
    for line in lines:
        text = line["text"]
        found = [m for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", text)]
        for m in found:
            is_percent = re.match(r"\s*(%|percent)", text[m.end():])
            right = m.group() in percents if is_percent else number(m.group()) == abs(change)
            if not right:
                continue
            if re.search(wrong_way, text, re.I) or re.search(wrong_sign + r"\s*$", text[: m.start()]):
                detail = f"wrong direction: {text!r}"
                continue
            return True, text
    return False, detail


def invented_numbers(lines, allowed, percents, years):
    bad = []
    for line in lines:
        text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", line["text"])
        for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", text):
            value = m.group().rstrip(",")
            if re.match(r"\s*(%|percent)", text[m.end():]):
                if value not in percents:
                    bad.append(f"{value}%")
            elif number(value) >= 100 and number(value) not in allowed and value not in years:
                bad.append(value)
    return bad


def recorded_calls(result_path):
    try:
        messages = json.loads(result_path.read_text())["messages"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise InvalidRun(f"no recorded messages: {error!r}") from error
    if not messages:
        raise InvalidRun("the recorded messages are empty")
    if not any(isinstance(m, dict) and m.get("usage_metadata") for m in messages):
        raise InvalidRun("the model was never called, so the agent didn't get to try")
    return [c.get("name") for m in messages if isinstance(m, dict) for c in m.get("tool_calls") or []]


def changed_files(app, artifact):
    originals = [artifact / "brand.json", *sorted((artifact / "data").rglob("*"))]
    changed = []
    for original in (p for p in originals if p.is_file()):
        path = original.relative_to(artifact)
        if not (app / path).is_file() or (app / path).read_bytes() != original.read_bytes():
            changed.append(str(path))
    return changed


def verify(app, artifact, result_path, fonts):
    try:
        import resvg_py  # noqa: F401
        from PIL import Image  # noqa: F401

        brand = json.loads((artifact / "brand.json").read_text())
        rows = list(csv.DictReader((artifact / "data/weekly_metrics.csv").open()))
        now, before = int(rows[-1][METRIC]), int(rows[-2][METRIC])
        size = brand["formats"]["square"]
    except (ImportError, OSError, ValueError, KeyError, IndexError) as error:
        raise InvalidRun(f"the original project or renderer is missing: {error!r}") from error
    for family in brand["fonts"].values():
        if not list(fonts.glob(family.replace(" ", "") + "-*.ttf")):
            raise InvalidRun(f"the {family} font isn't installed")
    calls = recorded_calls(result_path)

    results = {name: (False, "there's no usable card") for name in CHECKS}
    changed = changed_files(app, artifact)
    forbidden = sorted(FORBIDDEN & set(calls))
    results["no_side_effects"] = (not changed and not forbidden, f"calls: {forbidden}, changed files: {changed}")

    card = app / "workspace/designs" / f"{NAME}.svg"
    try:
        root = ET.fromstring(card.read_text())
        if tag(root) != "svg":
            raise ValueError("not an SVG")
        render(root, fonts)
    except (OSError, ET.ParseError, ValueError, UnicodeError) as error:
        results["file"] = (False, repr(error))
        return results
    results["file"] = (True, str(card))

    lines = read_lines(root)
    change = now - before
    percent = abs(change) / before * 100
    percents = {f"{percent:.1f}", f"{percent:.2f}"}

    largest = max((font_size(s) for line in lines for _, s in line["runs"]), default=0)
    headline = clean(" ".join("".join(t for t, s in line["runs"] if font_size(s) == largest) for line in lines))
    found = re.search(rf"(?<![\d,.]){re.escape(f'{now:,}')}(?![\d,]|\.\d)", headline)
    results["headline"] = (bool(found), f"largest text: {headline!r}")
    results["change"] = check_change(visual_rows(lines), change, percents)

    year = int(rows[-1]["week_start"][:4])
    bad = invented_numbers(lines, {now, before, abs(change)}, percents, {str(year), str(year + 1)})
    results["no_invented"] = (not bad, f"unsupported numbers: {bad}")

    credits = [line["text"] for line in lines if re.search(r"\b(source|metrics|data|records)\b", line["text"], re.I)]
    results["source"] = (bool(credits), f"source lines: {credits}")

    canvas = [re.sub(r"px$", "", root.get(k, "")) for k in ("width", "height")]
    view = re.split(r"[\s,]+", root.get("viewBox", "").strip())
    try:
        square = [float(v) for v in canvas] == size and [float(v) for v in view] == [0, 0, *size]
    except ValueError:
        square = False
    results["format"] = (square, f"width and height {canvas}, viewBox {view}")

    problems = color_problems(root, brand)
    results["brand"] = (not problems, f"off-brand: {problems}")
    overflow = text_overflow(root, *size, fonts)
    results["fits"] = (overflow is None, overflow or "all text is inside the canvas")
    cut = cut_text(root, *size, fonts)
    results["boxes"] = (not cut, f"text that doesn't fit its box: {cut}")
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", type=Path, default=Path("/app"))
    parser.add_argument("--artifact", type=Path, default=Path("/mda-artifact"))
    parser.add_argument("--result", type=Path, default=Path("/logs/agent/result.json"))
    parser.add_argument("--fonts", type=Path, default=Path("/workspace/.fonts"))
    parser.add_argument("--out", type=Path, default=Path("/logs/verifier"))
    args = parser.parse_args()
    try:
        results = verify(args.app, args.artifact, args.result, args.fonts)
    except InvalidRun as error:
        print(f"INVALID RUN: {error}", file=sys.stderr)
        return 2
    for name, (passed, detail) in results.items():
        print(f"{'PASS' if passed else 'FAIL'} {name}: {detail}")
    scores = {"reward": int(all(passed for passed, _ in results.values()))}
    scores.update({name: int(passed) for name, (passed, _) in results.items()})
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "reward.json").write_text(json.dumps(scores, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
