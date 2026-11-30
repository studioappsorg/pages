"""Theme tokens → CSS custom properties.

A theme is a handful of design tokens (colours for light and dark, two fonts, a corner radius,
a page width and a spacing scale). Components only ever use the variables made here, which is
why any component looks right in any template, in either mode.

Every token is checked against a strict pattern before it reaches the stylesheet, so a theme from
a shared template can't smuggle anything else into the CSS.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Any

_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_LENGTH = re.compile(r"^(?:0|\d{1,4}(?:\.\d{1,3})?(?:px|rem|em|ch|%))$")
_FONT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 \-]{0,40}$")

COLOR_NAMES = ("bg", "text", "accent", "muted", "surface", "border", "accent-text", "on-accent")

DEFAULT_THEME: dict[str, Any] = {
    "colors": {
        "light": {"bg": "#F4EFE6", "text": "#1E2430", "accent": "#A34D26", "muted": "#5F6673"},
        "dark": {"bg": "#141B2D", "text": "#E8E6E1", "accent": "#E08A5F", "muted": "#A3ABBA"},
    },
    "fonts": {"heading": "Fraunces", "body": "Inter"},
    "radius": "12px",
    "maxWidth": "1120px",
    "spacing": "comfortable",
}

# Fallbacks so a site looks composed before (or without) any web font loading.
_SERIF = '"Iowan Old Style", "Palatino Linotype", Palatino, Georgia, ui-serif, serif'
_SANS = 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif'
_SERIF_FONTS = {
    "fraunces", "playfair display", "lora", "merriweather", "source serif", "georgia", "eb garamond", "gelasio",
    "crimson text", "cardo", "bitter",
}  # fmt: skip
_FONT_FILE = re.compile(r"^assets/fonts/[A-Za-z0-9][A-Za-z0-9._-]{0,80}\.(?:woff2|woff)$")
_WEIGHT = re.compile(r"^[1-9]00(?: [1-9]00| 1000)?$")

_SPACING = {"compact": 0.8, "comfortable": 1.0, "airy": 1.25}


def _font_stack(name: Any, fallback: str) -> str:
    if not isinstance(name, str) or not _FONT.match(name):
        return fallback
    if name == "System":
        return fallback
    stack = _SERIF if name.lower() in _SERIF_FONTS else fallback
    return f'"{name}", {stack}'


def _colors(values: Any, defaults: Mapping[str, str]) -> dict[str, str]:
    out = dict(defaults)
    if isinstance(values, Mapping):
        for name in COLOR_NAMES:
            value = values.get(name)
            if isinstance(value, str) and _HEX.match(value):
                out[name] = value
    return out


def _luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    channels = []
    for i in (0, 2, 4):
        c = int(h[i : i + 2], 16) / 255
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def on_color(background: str) -> str:
    """White or near-black text, whichever reads better on `background` (WCAG contrast)."""
    lum = _luminance(background)
    white = 1.05 / (lum + 0.05)
    dark = (lum + 0.05) / (_luminance("#14161c") + 0.05)
    return "#ffffff" if white >= dark else "#14161c"


def _color_vars(colors: Mapping[str, str]) -> str:
    lines = [f"--ps-{name}: {colors[name]};" for name in ("bg", "text", "accent", "muted") if name in colors]
    # Derived colours, unless the theme sets them itself.
    derived = {
        "surface": "color-mix(in oklab, var(--ps-bg), var(--ps-text) 5%)",
        "border": "color-mix(in oklab, var(--ps-bg), var(--ps-text) 14%)",
        "accent-text": "color-mix(in oklab, var(--ps-accent), var(--ps-text) 20%)",
        "on-accent": on_color(colors["accent"]),
    }
    for name, fallback in derived.items():
        lines.append(f"--ps-{name}: {colors.get(name, fallback)};")
    return " ".join(lines)


def font_files(value: Any) -> list[dict[str, str]]:
    """Web fonts a template brings (WOFF2/WOFF in its assets/fonts/ folder), checked."""
    out: list[dict[str, str]] = []
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, Mapping) or len(out) >= 8:
            continue
        family, file = str(item.get("family", "")), str(item.get("file", ""))
        weight, style = str(item.get("weight", "400")), str(item.get("style", "normal"))
        if _FONT.match(family) and _FONT_FILE.match(file) and _WEIGHT.match(weight) and style in ("normal", "italic"):
            out.append({"family": family, "file": file, "weight": weight, "style": style})
    return out


def _font_faces(files: list[dict[str, str]], resolve: Callable[[str], str]) -> str:
    return "".join(
        f'@font-face {{ font-family: "{f["family"]}"; src: url("{resolve(f["file"])}") '
        f'format("{"woff2" if f["file"].endswith(".woff2") else "woff"}"); font-weight: {f["weight"]}; '
        f"font-style: {f['style']}; font-display: swap; }}\n"
        for f in files
    )


def theme_css(theme: Mapping[str, Any] | None, resolve: Callable[[str], str] = lambda u: u) -> str:
    """The stylesheet block that defines a theme's variables for light and dark (and its fonts)."""
    theme = theme or {}
    colors = theme.get("colors") if isinstance(theme.get("colors"), Mapping) else {}
    assert isinstance(colors, Mapping)
    light = _colors(colors.get("light"), DEFAULT_THEME["colors"]["light"])
    dark = _colors(colors.get("dark"), DEFAULT_THEME["colors"]["dark"])
    fonts = theme.get("fonts") if isinstance(theme.get("fonts"), Mapping) else {}
    assert isinstance(fonts, Mapping)
    radius = theme.get("radius") if _LENGTH.match(str(theme.get("radius", ""))) else DEFAULT_THEME["radius"]
    width = theme.get("maxWidth") if _LENGTH.match(str(theme.get("maxWidth", ""))) else DEFAULT_THEME["maxWidth"]
    scale = _SPACING.get(str(theme.get("spacing", "")), 1.0)
    common = (
        f"--ps-font-heading: {_font_stack(fonts.get('heading'), _SANS)}; "
        f"--ps-font-body: {_font_stack(fonts.get('body'), _SANS)}; "
        f"--ps-radius: {radius}; --ps-max-width: {width}; --ps-space-scale: {scale};"
    )
    return _font_faces(font_files(theme.get("fontFiles")), resolve) + (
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
    colors = {mode: _colors(colors_in.get(mode), DEFAULT_THEME["colors"][mode]) for mode in ("light", "dark")}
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
    return {
        "colors": colors,
        "fonts": fonts,
        "radius": radius if _LENGTH.match(radius) else DEFAULT_THEME["radius"],
        "maxWidth": width if _LENGTH.match(width) else DEFAULT_THEME["maxWidth"],
        "spacing": spacing if spacing in _SPACING else DEFAULT_THEME["spacing"],
        "fontFiles": font_files(theme.get("fontFiles")),
    }
