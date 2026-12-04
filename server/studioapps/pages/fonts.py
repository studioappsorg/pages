"""The brand's fonts: Google fonts chosen from the catalogue, and the brand's own uploaded fonts.

Both end up as files in the site's `assets/fonts/` folder, listed in the theme's `fontFiles`, so a
published site serves its fonts itself. Visitors never contact Google or a font service: that's
better for their privacy (a German court fined a site for sending visitors' addresses to Google
Fonts in 2022), loads faster, and works on any host.

**Google fonts** come from Fontsource (MIT), which packages every Google font as self-hostable files.
When a font is picked, Pages downloads just what a site needs, once, into a shared cache:

- a variable font: one file per alphabet and style, covering every weight;
- otherwise: regular, semibold and bold (as far as the font has them), and an italic;
- for Latin and, where the font has it, Latin Extended (ā, ł, ő… for te reo Māori, Polish, Turkish).
  The browser fetches the extended file only for a page that uses those letters.

Files come from jsDelivr's copy of the Fontsource packages on npm; if that can't be reached, from
the npm registry itself. PAGES_FONTS_CDN points at a different mirror.

**Uploaded fonts** are the brand's own licensed typefaces: WOFF2 and WOFF, or TTF and OTF, which are
converted to WOFF2. Each file is opened and checked as a font; its family, weight and style are read
from the font itself.
"""

from __future__ import annotations

import io
import json
import os
import re
import tarfile
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .config import Settings
from .render import webfonts
from .render.theme import MAX_FONT_FILES, font_files, normalise_theme
from .sites import assets_dir

CDN = os.environ.get("PAGES_FONTS_CDN", "https://cdn.jsdelivr.net/npm").rstrip("/")
REGISTRY = os.environ.get("PAGES_NPM_REGISTRY", "https://registry.npmjs.org").rstrip("/")
MAX_FONT = 5 * 1024 * 1024
MAX_PACKAGE = 60 * 1024 * 1024
UPLOAD_TYPES = (".woff2", ".woff", ".ttf", ".otf")
_SAFE = re.compile(r"[^a-z0-9]+")
_FAMILY_CHARS = re.compile(r"[^A-Za-z0-9 \-]+")


class FontError(ValueError):
    """A font couldn't be added; the message says why, for the person choosing it."""


# --------------------------------------------------------------------------- fetching


def _get(url: str, limit: int) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "StudioApps-Pages"})
    with urllib.request.urlopen(request, timeout=20) as reply:
        data: bytes = reply.read(limit + 1)
    if len(data) > limit:
        raise FontError("That font file is larger than expected.")
    return data


def _is_font(data: bytes) -> bool:
    return data[:4] in (b"wOF2", b"wOFF")


def _from_registry(package: str, names: list[str]) -> dict[str, bytes]:
    """Files from a Fontsource package's tarball on the npm registry (the fallback)."""
    meta = json.loads(_get(f"{REGISTRY}/{package}/latest", 1024 * 1024))
    tarball = str(meta["dist"]["tarball"])
    if not tarball.startswith(REGISTRY + "/"):
        raise FontError("The font package's address wasn't as expected.")
    wanted = {f"package/files/{n}": n for n in names}
    out: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(_get(tarball, MAX_PACKAGE)), mode="r:gz") as tar:
        for member in tar.getmembers():
            name = wanted.get(member.name)
            if name and member.isfile() and member.size <= MAX_FONT:
                handle = tar.extractfile(member)
                if handle is not None:
                    out[name] = handle.read()
    return out


def _cache(settings: Settings) -> Path:
    folder = settings.data_dir / "font-cache"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _fetch(settings: Settings, package: str, names: list[str]) -> dict[str, Path]:
    """The named files of a Fontsource package, from the cache or downloaded into it.
    Raises FontError if any can't be had."""
    folder = _cache(settings) / package.replace("/", "__").lstrip("@")
    folder.mkdir(parents=True, exist_ok=True)
    missing = [n for n in names if not (folder / n).is_file()]
    for name in list(missing):
        try:
            data = _get(f"{CDN}/{package}/files/{name}", MAX_FONT)
        except (OSError, FontError):
            break  # the CDN isn't answering: the registry has every file at once
        if _is_font(data):
            (folder / name).write_bytes(data)
            missing.remove(name)
    if missing:
        try:
            found = _from_registry(package, missing)
        except (OSError, ValueError, KeyError, tarfile.TarError) as exc:
            raise FontError("The font couldn't be downloaded. Check the server can reach the internet.") from exc
        for name, data in found.items():
            if _is_font(data):
                (folder / name).write_bytes(data)
        if any(not (folder / n).is_file() for n in missing):
            raise FontError("Some of the font's files couldn't be found.")
    return {n: folder / n for n in names}


# --------------------------------------------------------------------------- Google fonts


def _static_weights(font: Mapping[str, Any]) -> list[int]:
    """Regular, semibold (headings) and bold, as far as the font has them."""
    have = [int(w) for w in font["weights"]]
    regular = min(have, key=lambda w: abs(w - 400))
    chosen = [regular] + [w for w in (600, 700) if w in have]
    return sorted(set(chosen))


def _plan(font: Mapping[str, Any], variable: bool) -> tuple[str, list[dict[str, str]]]:
    """The package and the files to get: (package, [{name, weight, style, subset}])."""
    fid = font["id"]
    subsets = list(font["subsets"])
    styles = ["normal", "italic"] if font["italic"] else ["normal"]
    files: list[dict[str, str]] = []
    if variable:
        for style in styles:
            for subset in subsets:
                files.append({"name": f"{fid}-{subset}-wght-{style}.woff2", "weight": font["variable"],
                              "style": style, "subset": subset})  # fmt: skip
        return f"@fontsource-variable/{fid}", files
    weights = [(w, "normal") for w in _static_weights(font)]
    if font["italic"]:
        weights.append((min(font["weights"], key=lambda w: abs(int(w) - 400)), "italic"))
    for weight, style in weights:
        for subset in subsets:
            files.append({"name": f"{fid}-{subset}-{weight}-{style}.woff2", "weight": str(weight),
                          "style": style, "subset": subset})  # fmt: skip
    return f"@fontsource/{fid}", files


def add_google(settings: Settings, site_id: str, family: str) -> list[dict[str, str]]:
    """Download a Google font for a site (if it hasn't been) and return its `fontFiles` entries."""
    font = webfonts.find(family)
    if font is None:
        raise FontError(f"{family} isn't in the Google Fonts catalogue.")
    plans = [_plan(font, True), _plan(font, False)] if font["variable"] else [_plan(font, False)]
    for i, (package, files) in enumerate(plans):
        try:
            got = _fetch(settings, package, [f["name"] for f in files])
            break
        except FontError:
            if i == len(plans) - 1:
                raise
    target = assets_dir(settings, site_id) / "fonts"
    target.mkdir(parents=True, exist_ok=True)
    entries = []
    for f in files:
        destination = target / f["name"]
        if not destination.is_file():
            destination.write_bytes(got[f["name"]].read_bytes())
        entries.append({
            "family": font["family"], "file": f"assets/fonts/{f['name']}", "weight": f["weight"],
            "style": f["style"], "subset": f["subset"], "range": webfonts.unicode_range(font, f["subset"]),
            "source": "google",
        })  # fmt: skip
    return font_files(entries)


def sample(settings: Settings, font_id: str) -> Path:
    """A font's regular Latin file, for showing it in the picker (from the cache)."""
    font = webfonts.find_id(font_id)
    if font is None:
        raise FontError("No such font.")
    weight = min(font["weights"], key=lambda w: abs(int(w) - 400))
    name = f"{font['id']}-latin-{weight}-normal.woff2"
    return _fetch(settings, f"@fontsource/{font['id']}", [name])[name]


# --------------------------------------------------------------------------- uploads


def _family_name(raw: str) -> str:
    cleaned = " ".join(_FAMILY_CHARS.sub(" ", raw).split())[:41].strip(" -")
    if not cleaned or not cleaned[0].isalnum():
        raise FontError("The font's name couldn't be read.")
    return cleaned


def add_upload(settings: Settings, site_id: str, filename: str, data: bytes) -> dict[str, str]:
    """Check an uploaded font, convert it to WOFF2, keep it in the site's fonts and return its entry."""
    from fontTools.ttLib import TTFont, TTLibError  # type: ignore[import-untyped]

    if not filename.lower().endswith(UPLOAD_TYPES):
        raise FontError("Fonts can be WOFF2, WOFF, TTF or OTF files.")
    if len(data) > MAX_FONT:
        raise FontError("That font is larger than 5 MB.")
    try:
        font = TTFont(io.BytesIO(data), lazy=False)
        family = _family_name(re.sub(r"\s\d+pt$", "", str(font["name"].getBestFamilyName() or "")))
        axes = {a.axisTag: a for a in font["fvar"].axes} if "fvar" in font else {}
        if "wght" in axes:
            low = max(100, min(900, round(axes["wght"].minValue / 100) * 100))
            high = max(low, min(1000, round(axes["wght"].maxValue / 100) * 100))
            weight = str(low) if low == high else f"{low} {high}"
        else:
            weight = str(max(100, min(900, round(int(font["OS/2"].usWeightClass) / 100) * 100)))
        italic = bool(font["OS/2"].fsSelection & 1) or bool(font["head"].macStyle & 2)
        font.flavor = "woff2"
        out = io.BytesIO()
        font.save(out)
    except (TTLibError, KeyError, AttributeError, ValueError, AssertionError, OSError) as exc:
        if isinstance(exc, FontError):
            raise
        raise FontError("That file isn't a font Pages can read.") from exc
    style = "italic" if italic else "normal"
    target = assets_dir(settings, site_id) / "fonts"
    target.mkdir(parents=True, exist_ok=True)
    stem = f"{_SAFE.sub('-', family.lower()).strip('-')}-{weight.replace(' ', '-')}-{style}"
    name, n = f"{stem}.woff2", 1
    while (target / name).is_file() and (target / name).read_bytes() != out.getvalue():
        n += 1
        name = f"{stem}-{n}.woff2"
    (target / name).write_bytes(out.getvalue())
    entry = font_files([{"family": family, "file": f"assets/fonts/{name}", "weight": weight, "style": style,
                         "source": "upload"}])  # fmt: skip
    if not entry:
        raise FontError("That font's details couldn't be used.")
    return entry[0]


# --------------------------------------------------------------------------- saving the brand


def settle(
    settings: Settings, site_id: str, theme: Mapping[str, Any], before: Mapping[str, Any]
) -> tuple[dict[str, Any], list[str]]:
    """The brand as it will be saved, with its fonts in place, and any problems to mention.

    - A newly chosen font (heading or text) that's a Google font and isn't already among the
      brand's files is downloaded. Fonts chosen before this release stay as they were.
    - Google fonts no longer used are dropped. Template and uploaded fonts are kept.
    """
    theme = normalise_theme(theme)
    files = list(theme["fontFiles"])
    had = {str(f["family"]) for f in files}
    warnings: list[str] = []
    old_fonts = before.get("fonts") if isinstance(before.get("fonts"), Mapping) else {}
    assert isinstance(old_fonts, Mapping)
    for role in ("heading", "body"):
        family = str(theme["fonts"][role])
        if family in had or family == old_fonts.get(role) or webfonts.find(family) is None:
            continue
        try:
            added = add_google(settings, site_id, family)
        except FontError as exc:
            warnings.append(f"{family}: {exc} Visitors see a similar font in its place.")
            continue
        files += added
        had.add(family)
    used = {str(theme["fonts"]["heading"]), str(theme["fonts"]["body"])}
    files = [f for f in files if f.get("source") != "google" or f["family"] in used]
    if len(files) > MAX_FONT_FILES:
        warnings.append(f"A brand can have {MAX_FONT_FILES} font files; the last ones were left out.")
    theme["fontFiles"] = font_files(files)
    return theme, warnings


def tidy(settings: Settings, site_id: str, theme: Mapping[str, Any]) -> None:
    """Delete font files in the site's fonts folder that the brand no longer uses (Google fonts
    changed, uploads removed). The fonts it lists, and any other files there (a licence), stay."""
    folder = assets_dir(settings, site_id) / "fonts"
    if not folder.is_dir():
        return
    keep = {f["file"].removeprefix("assets/fonts/") for f in font_files(theme.get("fontFiles"))}
    for file in folder.iterdir():
        if file.is_file() and file.suffix in (".woff2", ".woff") and file.name not in keep:
            file.unlink()


def unused_font_file(theme: Mapping[str, Any], rel: str) -> bool:
    """Whether `rel` (a path in assets/) is a font file the brand doesn't use, so publishing skips it."""
    if not rel.startswith("fonts/") or not rel.endswith((".woff2", ".woff")):
        return False
    return f"assets/{rel}" not in {f["file"] for f in font_files(theme.get("fontFiles"))}
