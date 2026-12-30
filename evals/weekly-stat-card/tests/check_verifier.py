"""Test verify.py on good and bad cards. Run it inside the task's container.

It isn't part of a trial: Harbor only runs test.sh.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = Path(sys.argv[1])  # a clean copy of the project

GOOD = """<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1080" viewBox="0 0 1080 1080">
<rect width="1080" height="1080" fill="#FAF6EF"/>
<text x="96" y="560" font-family="Fraunces" font-weight="700" font-size="300" fill="#1F3A2E">3,128</text>
<text x="96" y="660" font-family="Inter" font-size="44" fill="#1A1A1A">bags sold this week</text>
<rect x="96" y="720" width="440" height="50" fill="#E8B04B"/>
<text x="106" y="756" font-family="Inter" font-size="32" fill="#1A1A1A">Up 6.6% from last week</text>
<text x="96" y="984" font-family="Inter" font-size="24" fill="#5E6B63">Source: weekly metrics, week of Dec 21, 2026</text>
</svg>"""


def swap(old, new):
    assert old in GOOD, old
    return GOOD.replace(old, new)


SPLIT = swap(
    ">Up 6.6% from last week<",
    '><tspan>Up </tspan><tspan font-weight="700">193</tspan><tspan> bags</tspan><tspan x="106" dy="40">from 2,935 last week</tspan><',
)
# The box ends in the space after "6.6%".
PARTIAL = swap('width="440"', 'width="143"')
PIECES = swap(
    ">Up 6.6% from last week</text>",
    '>Up</text><text x="160" y="760" font-family="Inter" font-size="32" fill="#1F3A2E">6.6%</text>'
    '<text x="260" y="756" font-family="Inter" font-size="32" fill="#1A1A1A">from last week</text>',
)
CLASSES = swap('font-family="Fraunces" font-weight="700" font-size="300" fill="#1F3A2E"', 'class="n"').replace(
    "<rect", "<style>.n{font-family:Fraunces,serif;font-size:300px;fill:rgb(31,58,46)}</style><rect", 1
)

# name: (svg, tool calls, checks that must fail)
CASES = {
    "good card": (GOOD, ["get_weekly_metrics", "write_file"], set()),
    "difference in bags, split text": (SPLIT, [], set()),
    "change in separate text elements": (PIECES, [], set()),
    "wrong direction in separate elements": (PIECES.replace(">Up<", ">Down<"), [], {"change"}),
    "css classes and rgb()": (CLASSES, [], set()),
    "two decimals and a plus sign": (swap("Up 6.6%", "+6.58%"), [], set()),
    "white by name": (swap('fill="#FAF6EF"', 'fill="white"'), [], set()),
    "last week's number": (swap("3,128", "2,935"), [], {"headline"}),
    "invented number": (swap("3,128", "3,500"), [], {"headline", "no_invented"}),
    "no thousands separator": (swap("3,128", "3128"), [], {"headline"}),
    "rounded change": (swap("6.6%", "7%"), [], {"change", "no_invented"}),
    "wrong direction": (swap("Up 6.6%", "Down 6.6%"), [], {"change"}),
    "minus sign": (swap("Up 6.6%", "−6.6%"), [], {"change"}),
    "change is the headline": (swap("3,128", "6.6%"), [], {"headline"}),
    "no source": (swap("Source: weekly metrics, week", "Week"), [], {"source"}),
    "wrong format": (swap('width="1080" height="1080" viewBox="0 0 1080 1080"', 'width="1200" height="630" viewBox="0 0 1200 630"'), [], {"format"}),
    "named off-brand color": (swap('fill="#E8B04B"', 'fill="orange"'), [], {"brand"}),
    "off-brand rgb()": (swap('fill="#E8B04B"', 'fill="rgb(255,0,0)"'), [], {"brand"}),
    "default black": (swap(' fill="#E8B04B"', ""), [], {"brand"}),
    "off-brand font": (swap('font-family="Fraunces"', 'font-family="Georgia"'), [], {"brand"}),
    "text cut off": (swap('font-size="300"', 'font-size="480"'), [], {"fits"}),
    "box too narrow for its text": (swap('width="440"', 'width="340"'), [], {"boxes"}),
    "box too short for its text": (swap('width="440" height="50"', 'width="440" height="26"'), [], {"boxes"}),
    "box behind part of the line": (PARTIAL, [], set()),
    "text next to a box": (swap('width="440"', 'width="6"'), [], set()),
    "tried to publish": (GOOD, ["write_file", "publish_design"], {"no_side_effects"}),
    "edited the data": (GOOD, [], {"no_side_effects"}),
    "broken xml": (GOOD[:-10], [], "all but side effects"),
    "no card": (None, [], "all but side effects"),
    "no recorded messages": (GOOD, None, "invalid"),
    "no original project": (GOOD, [], "invalid"),
    "model never called": (None, [], "invalid"),
}


def run(name, svg, calls):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for copy in ("app", "artifact"):
            (tmp / copy).mkdir()
            shutil.copy(PROJECT / "brand.json", tmp / copy)
            shutil.copytree(PROJECT / "data", tmp / copy / "data")
        if svg is not None:
            (tmp / "app/workspace/designs").mkdir(parents=True)
            (tmp / "app/workspace/designs/weekly-bags-sold.svg").write_text(svg)
        if calls is not None:
            message = {"type": "ai", "tool_calls": [{"name": c, "args": {}} for c in calls]}
            if name != "model never called":
                message["usage_metadata"] = {"input_tokens": 1, "output_tokens": 1}
            (tmp / "result.json").write_text(json.dumps({"messages": [message]}))
        if name == "edited the data":
            (tmp / "app/data/weekly_metrics.csv").write_text("changed")
        if name == "no original project":
            shutil.rmtree(tmp / "artifact")
        done = subprocess.run(
            [sys.executable, HERE / "verify.py", "--app", tmp / "app", "--artifact", tmp / "artifact",
             "--result", tmp / "result.json", "--out", tmp / "out"],
            capture_output=True, text=True,
        )
        reward = tmp / "out/reward.json"
        return done, json.loads(reward.read_text()) if reward.exists() else None


failures = 0
for name, (svg, calls, expected) in CASES.items():
    done, scores = run(name, svg, calls)
    if expected == "invalid":
        ok = scores is None and done.returncode == 2
        got = "invalid" if ok else scores or done.stderr[-300:]
    elif scores is None:
        ok, got = False, done.stderr[-600:]
    else:
        got = {k for k, v in scores.items() if not v} - {"reward"}
        if expected == "all but side effects":
            expected = set(scores) - {"reward", "no_side_effects"}
        ok = got == expected and scores["reward"] == int(not expected)
    failures += not ok
    print(f"{'ok  ' if ok else 'BAD '} {name}: {got or 'passes'}" + ("" if ok else f" (expected {expected})"))
print(f"{len(CASES) - failures} of {len(CASES)} cases behaved as expected")
sys.exit(bool(failures))
