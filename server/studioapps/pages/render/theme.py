"""Theme tokens → CSS custom properties. In the editor this is the site's **brand**.

A brand is a handful of design tokens: the logo, colours (chosen for light; dark made from them
unless adjusted), two fonts, a corner radius, a button style, a page width and a spacing scale.
Components only ever use the variables made here, which is why any component looks right in any
template, in either mode.

Every token is checked against a strict pattern before it reaches the stylesheet, so a theme from
a shared template can't smuggle anything else into the CSS.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Any

from . import brand, webfonts

_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_LENGTH = re.compile(r"^(?:0|\d{1,4}(?:\.\d{1,3})?(?:px|rem|em|ch|%))$")
_FONT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 \-]{0,40}$")

COLOR_NAMES = brand.ALL
_LOGO = re.compile(r"^(?:media|assets)/[A-Za-z0-9][A-Za-z0-9._/-]{0,200}\.(?:webp|png|jpe?g|avif|gif|svg)$")
LOGO_ROLES = ("main", "dark", "mark")
BUTTONS = {"rounded": "calc(var(--ps-radius) * 0.75)", "pill": "999px", "square": "0px"}

DEFAULT_THEME: dict[str, Any] = {
    "colors": {
        "light": {"bg": "#F4EFE6", "text": "#1E2430", "accent": "#A34D26"},
        "dark": {},
    },
    "darkMode": "auto",
    "fonts": {"heading": "Fraunces", "body": "Inter"},
    "radius": "12px",
    "buttons": "rounded",
    "maxWidth": "1120px",
    "spacing": "comfortable",
    "logo": {},
    "modeSwitch": True,
    "reveal": False,
}

# Fallbacks so a site looks composed before (or without) any web font loading.
_SERIF = '"Iowan Old Style", "Palatino Linotype", Palatino, Georgia, ui-serif, serif'
_SANS = 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif'
_MONO = 'ui-monospace, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace'
_SERIF_FONTS = {
    "fraunces", "playfair display", "lora", "merriweather", "source serif", "georgia", "eb garamond", "gelasio",
    "crimson text", "cardo", "bitter",
}  # fmt: skip
_FONT_FILE = re.compile(r"^assets/fonts/[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.(?:woff2|woff)$")
_WEIGHT = re.compile(r"^[1-9]00(?: [1-9]00| 1000)?$")
# A Google font's files are split by alphabet: Latin, and Latin Extended (ā, ł, ő, ş…), which the
# browser fetches only for a page that uses those letters.
_SUBSETS = ("latin", "latin-ext")
_RANGE = re.compile(
    r"^U\+[0-9A-Fa-f?]{1,6}(?:-[0-9A-Fa-f]{1,6})?(?:,\s*U\+[0-9A-Fa-f?]{1,6}(?:-[0-9A-Fa-f]{1,6})?){0,80}$"
)
FONT_SOURCES = ("google", "upload")
MAX_FONT_FILES = 24

_SPACING = {"compact": 0.8, "comfortable": 1.0, "airy": 1.25}


def _font_stack(name: Any, fallback: str) -> str:
    if not isinstance(name, str) or not _FONT.match(name):
        return fallback
    if name == "System":
        return fallback
    kind = webfonts.kind(name)
    if kind == "serif" or (kind is None and name.lower() in _SERIF_FONTS):
        stack = _SERIF
    elif kind == "mono":
        stack = _MONO
    else:
        stack = fallback
    return f'"{name}", {stack}'


def _colors(values: Any) -> dict[str, str]:
    """The valid colours in `values` (hex only, known names only)."""
    out: dict[str, str] = {}
    if isinstance(values, Mapping):
        for name in COLOR_NAMES:
            value = values.get(name)
            if isinstance(value, str) and _HEX.match(value):
                out[name] = value
    return out


def dark_mode(theme: Mapping[str, Any]) -> str:
    """ "auto" (dark made from light) or "custom" (adjusted by hand). Themes from before 0.11 with
    their own dark colours are "custom", so they look exactly as they did."""
    mode = theme.get("darkMode")
    if mode in ("auto", "custom"):
        return str(mode)
    colors = theme.get("colors") if isinstance(theme.get("colors"), Mapping) else {}
    return "custom" if isinstance(colors, Mapping) and _colors(colors.get("dark")) else "auto"


def color_sets(theme: Mapping[str, Any] | None) -> dict[str, dict[str, str]]:
    """The chosen and the complete colours for both modes:
    `{"light": chosen, "dark": chosen, "lightAll": every colour, "darkAll": every colour}`."""
    theme = theme or {}
    colors = theme.get("colors") if isinstance(theme.get("colors"), Mapping) else {}
    assert isinstance(colors, Mapping)
    light = {**DEFAULT_THEME["colors"]["light"], **_colors(colors.get("light"))}
    made = brand.dark_from(light)
    dark = {**made, **_colors(colors.get("dark"))} if dark_mode(theme) == "custom" else made
    return {"light": light, "dark": dark, "lightAll": brand.complete(light), "darkAll": brand.complete(dark)}


def _color_vars(colors: Mapping[str, str]) -> str:
    return " ".join(f"--ps-{name}: {colors[name]};" for name in COLOR_NAMES if name in colors)


def logo(theme: Mapping[str, Any] | None) -> dict[str, str]:
    """The brand's logo files (main, dark, mark), checked."""
    value = (theme or {}).get("logo")
    out: dict[str, str] = {}
    if isinstance(value, Mapping):
        for role in LOGO_ROLES:
            path = value.get(role)
            if isinstance(path, str) and _LOGO.match(path) and ".." not in path:
                out[role] = path
    return out


def reveal(theme: Mapping[str, Any] | None) -> bool:
    """Whether sections gently appear as they scroll into view (off unless chosen)."""
    return (theme or {}).get("reveal") is True


def mode_switch(theme: Mapping[str, Any] | None) -> bool:
    value = (theme or {}).get("modeSwitch")
    return value if isinstance(value, bool) else True


def font_files(value: Any) -> list[dict[str, str]]:
    """The brand's web font files (WOFF2/WOFF in the site's assets/fonts/ folder), checked: ones a
    template brings, Google fonts chosen on the Brand screen (`"source": "google"`, one file per
    alphabet with its `range`) and the brand's own uploaded fonts (`"source": "upload"`)."""
    out: list[dict[str, str]] = []
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, Mapping) or len(out) >= MAX_FONT_FILES:
            continue
        family, file = str(item.get("family", "")), str(item.get("file", ""))
        weight, style = str(item.get("weight", "400")), str(item.get("style", "normal"))
        if _FONT.match(family) and _FONT_FILE.match(file) and _WEIGHT.match(weight) and style in ("normal", "italic"):
            entry = {"family": family, "file": file, "weight": weight, "style": style}
            subset, rng, source = item.get("subset"), item.get("range"), item.get("source")
            if subset in _SUBSETS:
                entry["subset"] = str(subset)
            if isinstance(rng, str) and len(rng) <= 2000 and _RANGE.match(rng):
                entry["range"] = rng
            if source in FONT_SOURCES:
                entry["source"] = str(source)
            out.append(entry)
    return out


def font_preloads(theme: Mapping[str, Any] | None, resolve: Callable[[str], str] = lambda u: u) -> str:
    """`<link rel="preload">` for the brand's heading and body fonts (upright WOFF2, up to three
    files), so the browser fetches them with the page rather than after the styles. Text is then drawn
    in them from the start, instead of in the fallback first and moved when they arrive (a layout
    shift)."""
    files = _preloaded(theme or {})
    return "".join(
        f'<link rel="preload" href="{resolve(f["file"])}" as="font" type="font/woff2" crossorigin>' for f in files
    )


def _covers(weight: str, wanted: int) -> int:
    """How far a file's weight (or range, "100 900") is from `wanted`: 0 when it covers it."""
    low, _, high = weight.partition(" ")
    lo, hi = int(low), int(high or low)
    return 0 if lo <= wanted <= hi else min(abs(lo - wanted), abs(hi - wanted))


def _preloaded(theme: Mapping[str, Any]) -> list[dict[str, str]]:
    """One file each for the heading font (at the headings' weight, 600) and the text font (400):
    upright WOFF2 with Latin letters, the closest weight there is."""
    fonts = theme.get("fonts") if isinstance(theme.get("fonts"), Mapping) else {}
    assert isinstance(fonts, Mapping)
    files = [f for f in font_files(theme.get("fontFiles"))
             if f["style"] == "normal" and f["file"].endswith(".woff2") and f.get("subset", "latin") == "latin"]  # fmt: skip
    out: list[dict[str, str]] = []
    for role, wanted in (("heading", 600), ("body", 400)):
        mine = [f for f in files if f["family"] == str(fonts.get(role, ""))]
        if mine:
            best = min(mine, key=lambda f: _covers(f["weight"], wanted))
            if best not in out:
                out.append(best)
    return out


def _font_faces(files: list[dict[str, str]], resolve: Callable[[str], str], early: list[dict[str, str]]) -> str:
    """The fonts' @font-face rules. The preloaded ones are `font-display: optional`: they arrive with
    the page, so they're used from the first paint and text never jumps when a font lands. On a very
    slow first visit the fallback is kept for that page, and the font is there (cached) from the next
    page on. Other files (italics, say) swap in when they arrive."""
    return "".join(
        f'@font-face {{ font-family: "{f["family"]}"; src: url("{resolve(f["file"])}") '
        f'format("{"woff2" if f["file"].endswith(".woff2") else "woff"}"); font-weight: {f["weight"]}; '
        f"font-style: {f['style']}; font-display: {'optional' if f in early else 'swap'};"
        + (f" unicode-range: {f['range']};" if f.get("range") else "")
        + " }\n"
        for f in files
    )


def theme_css(theme: Mapping[str, Any] | None, resolve: Callable[[str], str] = lambda u: u) -> str:
    """The stylesheet block that defines a theme's variables for light and dark (and its fonts)."""
    theme = theme or {}
    sets = color_sets(theme)
    light, dark = sets["lightAll"], sets["darkAll"]
    buttons = BUTTONS.get(str(theme.get("buttons", "")), BUTTONS["rounded"])
    fonts = theme.get("fonts") if isinstance(theme.get("fonts"), Mapping) else {}
    assert isinstance(fonts, Mapping)
    radius = theme.get("radius") if _LENGTH.match(str(theme.get("radius", ""))) else DEFAULT_THEME["radius"]
    width = theme.get("maxWidth") if _LENGTH.match(str(theme.get("maxWidth", ""))) else DEFAULT_THEME["maxWidth"]
    scale = _SPACING.get(str(theme.get("spacing", "")), 1.0)
    common = (
        f"--ps-font-heading: {_font_stack(fonts.get('heading'), _SANS)}; "
        f"--ps-font-body: {_font_stack(fonts.get('body'), _SANS)}; "
        f"--ps-radius: {radius}; --ps-button-radius: {buttons}; --ps-max-width: {width}; "
        f"--ps-space-scale: {scale};"
    )
    return _font_faces(font_files(theme.get("fontFiles")), resolve, _preloaded(theme)) + (
        f":root {{ {common} {_color_vars(light)} color-scheme: light; }}\n"
        f"@media (prefers-color-scheme: dark) {{ :root:not([data-theme='light']) "
        f"{{ {_color_vars(dark)} color-scheme: dark; }} }}\n"
        f":root[data-theme='dark'] {{ {_color_vars(dark)} color-scheme: dark; }}\n"
    )


FONT_CHOICES = (
    "Inter", "System", "Fraunces", "Lora", "Playfair Display", "Merriweather", "Source Serif", "EB Garamond",
    "Georgia", "Work Sans", "Manrope", "DM Sans", "Gelasio",
)  # fmt: skip


def normalise_theme(theme: Any) -> dict[str, Any]:
    """Keep only valid tokens (for saving). Anything unrecognised or malformed is dropped, and
    missing tokens take the defaults, so a saved theme is always complete and safe."""
    theme = theme if isinstance(theme, Mapping) else {}
    colors_in = theme.get("colors") if isinstance(theme.get("colors"), Mapping) else {}
    assert isinstance(colors_in, Mapping)
    mode = dark_mode(theme)
    colors = {
        "light": {**DEFAULT_THEME["colors"]["light"], **_colors(colors_in.get("light"))},
        "dark": _colors(colors_in.get("dark")) if mode == "custom" else {},
    }
    fonts_in = theme.get("fonts") if isinstance(theme.get("fonts"), Mapping) else {}
    assert isinstance(fonts_in, Mapping)
    fonts = {
        role: (fonts_in.get(role) if isinstance(fonts_in.get(role), str) and _FONT.match(fonts_in[role])
               else DEFAULT_THEME["fonts"][role])
        for role in ("heading", "body")
    }  # fmt: skip
    radius = str(theme.get("radius", ""))
    width = str(theme.get("maxWidth", ""))
    spacing = str(theme.get("spacing", ""))
    buttons = str(theme.get("buttons", ""))
    return {
        "colors": colors,
        "darkMode": mode,
        "fonts": fonts,
        "radius": radius if _LENGTH.match(radius) else DEFAULT_THEME["radius"],
        "buttons": buttons if buttons in BUTTONS else DEFAULT_THEME["buttons"],
        "maxWidth": width if _LENGTH.match(width) else DEFAULT_THEME["maxWidth"],
        "spacing": spacing if spacing in _SPACING else DEFAULT_THEME["spacing"],
        "fontFiles": font_files(theme.get("fontFiles")),
        "logo": logo(theme),
        "modeSwitch": mode_switch(theme),
        "reveal": reveal(theme),
    }


def brand_report(theme: Mapping[str, Any]) -> dict[str, Any]:
    """For the Brand screen: every colour in both modes, and the contrast checks that fail, with fixes."""
    sets = color_sets(theme)
    return {
        "colors": {"light": sets["lightAll"], "dark": sets["darkAll"]},
        "contrast": {
            "light": brand.contrast_report(sets["lightAll"], sets["light"]),
            "dark": brand.contrast_report(sets["darkAll"], sets["dark"]),
        },
    }
