"""The Google Fonts catalogue (google-fonts.json, made by scripts/google_fonts_index.py).

It lists every Google font with Latin letters: name, kind, weights, styles, whether it's variable,
its licence and the character ranges of its Latin and Latin Extended files. The Brand screen's font
picker searches it; fonts.py uses it to download just the files a chosen font needs; and the theme
uses a font's kind to pick a fallback that looks like it while it loads.
"""

from __future__ import annotations

import json
from functools import cache
from importlib import resources
from typing import Any


@cache
def _data() -> dict[str, Any]:
    text = resources.files(__package__).joinpath("google-fonts.json").read_text(encoding="utf-8")
    data: dict[str, Any] = json.loads(text)
    return data


@cache
def _by_family() -> dict[str, dict[str, Any]]:
    return {f["family"].lower(): f for f in _data()["fonts"]}


def catalogue() -> list[dict[str, Any]]:
    """Every font, for the picker: id, family, kind, weights, italic, variable and licence."""
    return [{k: v for k, v in f.items() if k != "subsets"} for f in _data()["fonts"]]


def find(family: str) -> dict[str, Any] | None:
    """A font by its family name (any case), or None if it isn't a Google font."""
    return _by_family().get(family.strip().lower()) if isinstance(family, str) else None


def find_id(font_id: str) -> dict[str, Any] | None:
    return next((f for f in _data()["fonts"] if f["id"] == font_id), None)


def unicode_range(font: dict[str, Any], subset: str) -> str:
    """The characters a font's file for `subset` covers, for @font-face's unicode-range."""
    ref = font["subsets"].get(subset)
    return "" if ref is None else str(_data()["ranges"][ref])


def kind(family: str) -> str | None:
    """ "serif", "sans", "display", "hand" or "mono" for a Google font; None for any other."""
    font = find(family)
    return None if font is None else str(font["kind"])
