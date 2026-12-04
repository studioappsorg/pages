"""Make Pages' icon sets from their npm packages:

- server/studioapps/pages/render/icons.json: every Lucide icon (ISC), with its search words.
- server/studioapps/pages/render/brand-icons.json: Font Awesome Free's brand icons (icons CC BY 4.0,
  code MIT): Facebook, Instagram, LinkedIn and the rest, which Lucide doesn't draw. Their names start
  with "brand-" ("brand-facebook").

Both are kept as SVG shapes only, drawn into pages as plain inline SVG: no icon font, no script.

    cd /tmp && npm pack lucide-static @fortawesome/fontawesome-free
    mkdir lucide fa && tar xzf lucide-static-*.tgz -C lucide && tar xzf fortawesome-fontawesome-free-*.tgz -C fa
    python3 scripts/icons.py /tmp/lucide/package /tmp/fa/package
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

RENDER = Path(__file__).resolve().parent.parent / "server/studioapps/pages/render"
_INNER = re.compile(r"<svg[^>]*>(.*)</svg>", re.S)
_VIEWBOX = re.compile(r'viewBox="([0-9. ]+)"')
_COMMENT = re.compile(r"<!--.*?-->", re.S)


def _compact(shapes: str) -> str:
    return re.sub(r"\s+/>", " />", re.sub(r"\s+", " ", shapes)).replace("> <", "><").strip()


def lucide(folder: Path) -> None:
    version = json.loads((folder / "package.json").read_text())["version"]
    tags = json.loads((folder / "tags.json").read_text())
    icons, words = {}, {}
    for svg in sorted((folder / "icons").glob("*.svg")):
        match = _INNER.search(_COMMENT.sub("", svg.read_text()))
        if match:
            icons[svg.stem] = _compact(match.group(1))
            words[svg.stem] = " ".join(dict.fromkeys(t.lower() for t in tags.get(svg.stem, [])))
    (RENDER / "icons.json").write_text(json.dumps({
        "source": f"Lucide {version} (lucide-static), ISC licence: see ICONS-LICENSE.txt",
        "icons": icons,
        "tags": words,
    }, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"{len(icons)} Lucide icons")


def brands(folder: Path) -> None:
    version = json.loads((folder / "package.json").read_text())["version"]
    meta = yaml.safe_load((folder / "metadata/icons.yml").read_text())
    icons, labels, words = {}, {}, {}
    for svg in sorted((folder / "svgs/brands").glob("*.svg")):
        text = _COMMENT.sub("", svg.read_text())
        inner, box = _INNER.search(text), _VIEWBOX.search(text)
        if not inner or not box:
            continue
        name = f"brand-{svg.stem}"
        icons[name] = {"viewBox": box.group(1), "shapes": _compact(inner.group(1).replace(' fill="currentColor"', ""))}
        info = meta.get(svg.stem) or {}
        labels[name] = str(info.get("label") or svg.stem)
        terms = ((info.get("search") or {}).get("terms")) or []
        words[name] = " ".join(dict.fromkeys(str(t).lower() for t in terms))
    (RENDER / "brand-icons.json").write_text(json.dumps({
        "source": f"Font Awesome Free {version} brand icons: icons CC BY 4.0, code MIT; see ICONS-LICENSE.txt",
        "credit": f"Font Awesome Free {version} by @fontawesome - https://fontawesome.com License - "
                  "https://fontawesome.com/license/free (Icons: CC BY 4.0) Copyright Fonticons, Inc.",
        "icons": icons,
        "labels": labels,
        "tags": words,
    }, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"{len(icons)} brand icons")


if __name__ == "__main__":
    lucide(Path(sys.argv[1]))
    brands(Path(sys.argv[2]))
