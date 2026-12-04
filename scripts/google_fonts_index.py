"""Make Pages' index of the Google Fonts catalogue (server/studioapps/pages/render/google-fonts.json).

The index lists every Google font that has Latin letters: its name, kind (serif, sans-serif…), the
weights and styles it comes in, whether it's a variable font, its licence and the character ranges
of its Latin and Latin Extended files. The font picker searches it, and Pages uses it to download
just the files a chosen font needs from Fontsource. No font files are in the index itself.

It's made from Fontsource's google-font-metadata package (MIT), so updating it is:

    cd /tmp && npm pack google-font-metadata && mkdir gfm && tar xzf google-font-metadata-*.tgz -C gfm
    python3 scripts/google_fonts_index.py /tmp/gfm/package/data
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "server/studioapps/pages/render/google-fonts.json"
SUBSETS = ("latin", "latin-ext")
KINDS = {"sans-serif": "sans", "serif": "serif", "display": "display", "handwriting": "hand", "monospace": "mono"}


def _licence(entry: dict | None) -> str:
    kind = str(((entry or {}).get("license") or {}).get("type", ""))
    if "Open Font" in kind:
        return "OFL-1.1"
    if "Apache" in kind:
        return "Apache-2.0"
    if "Ubuntu" in kind:
        return "UFL-1.0"
    return kind or "OFL-1.1"


def main(data_dir: str) -> None:
    folder = Path(data_dir)
    fonts = json.loads((folder / "google-fonts-v2.json").read_text())
    licences = json.loads((folder / "licenses.json").read_text())
    variable = {v["id"]: v["axes"] for v in json.loads((folder / "variable-response.json").read_text())}
    version = json.loads((folder.parent / "package.json").read_text()).get("version", "")

    ranges: list[str] = []
    out = []
    for fid in sorted(fonts):
        f = fonts[fid]
        if "latin" not in f["subsets"]:
            continue
        subsets = [s for s in SUBSETS if s in f["subsets"]]
        refs = []
        for s in subsets:
            r = f["unicodeRange"][s]
            if r not in ranges:
                ranges.append(r)
            refs.append(ranges.index(r))
        wght = (variable.get(fid) or {}).get("wght")
        out.append({
            "id": fid,
            "family": f["family"],
            "kind": KINDS.get(f.get("category", ""), "sans"),
            "weights": sorted(int(w) for w in f["weights"]),
            "italic": "italic" in f["styles"],
            # A variable font's weight range ("100 900"): one file covers every weight.
            "variable": f"{wght['min']} {wght['max']}" if wght and wght["min"] != wght["max"] else "",
            "subsets": dict(zip(subsets, refs, strict=True)),
            "licence": _licence(licences.get(fid)),
        })
    OUT.write_text(json.dumps({
        "source": f"Google Fonts via Fontsource (google-font-metadata {version}, MIT). Fonts: see each font's licence.",
        "ranges": ranges,
        "fonts": out,
    }, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"{len(out)} fonts, {len(ranges)} ranges → {OUT}")


if __name__ == "__main__":
    main(sys.argv[1])
