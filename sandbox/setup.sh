#!/usr/bin/env bash
# Runs once, when the sandbox image is baked. Keep it fast: it has to finish
# within one command's time limit.
set -euo pipefail
pip install --no-cache-dir --root-user-action=ignore resvg-py==0.5.0 fonttools==4.60.1

# Bake in the brand's fonts. LangSmith's default sandbox network policy blocks
# Google Fonts but allows npm, so get the same fonts from Fontsource. render.py
# finds them in /workspace/.fonts and skips its own download.
# If you change the fonts in brand.json, change them here too: "Family=npm-name@version".
# Stay on Fontsource 5.2: later versions may drop the .woff files this needs.
python - "Fraunces=fraunces@5.2.9" "Inter=inter@5.2.8" <<'PY'
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

from fontTools.ttLib import TTFont

out = Path("/workspace/.fonts")
out.mkdir(parents=True, exist_ok=True)
for arg in sys.argv[1:]:
    family, spec = arg.split("=")
    package, version = spec.split("@")
    url = f"https://registry.npmjs.org/@fontsource/{package}/-/{package}-{version}.tgz"
    data = urllib.request.urlopen(url, timeout=60).read()
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        for weight in (400, 500, 600, 700):
            # resvg can't read WOFF, so unpack each one to a TTF.
            woff = tar.extractfile(f"package/files/{package}-latin-{weight}-normal.woff").read()
            font = TTFont(io.BytesIO(woff))
            font.flavor = None
            # Match the family name the SVGs ask for, and the real weight.
            for name_id in (1, 16):
                font["name"].setName(family, name_id, 3, 1, 0x409)
            font["OS/2"].usWeightClass = weight
            font.save(out / f"{family.replace(' ', '')}-{weight}.ttf")
    print(f"Installed {family}")
PY
