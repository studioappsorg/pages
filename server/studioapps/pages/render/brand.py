"""Brand colours: the dark set made from the light one, and readable-contrast checks.

Colours are worked in OKLCH (lightness, chroma, hue), where changing lightness keeps a colour
recognisably the same: a rust accent stays rust in dark mode, only lighter. Contrast is the WCAG 2
ratio. Everything here is plain arithmetic on hex strings, so it runs the same for saving, the
preview and publishing.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

# --------------------------------------------------------------------------- conversions

Oklch = tuple[float, float, float]


def _to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _from_linear(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255


def _hex(r: float, g: float, b: float) -> str:
    return "#" + "".join(f"{round(min(1.0, max(0.0, c)) * 255):02X}" for c in (r, g, b))


def to_oklch(hex_color: str) -> Oklch:
    r, g, b = (_to_linear(c) for c in _rgb(hex_color))
    lms = (
        0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
        0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
        0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b,
    )
    lc, mc, sc = (math.copysign(abs(v) ** (1 / 3), v) for v in lms)
    lightness = 0.2104542553 * lc + 0.7936177850 * mc - 0.0040720468 * sc
    a = 1.9779984951 * lc - 2.4285922050 * mc + 0.4505937099 * sc
    b2 = 0.0259040371 * lc + 0.7827717662 * mc - 0.8086757660 * sc
    return lightness, math.hypot(a, b2), math.degrees(math.atan2(b2, a)) % 360


def _linear_rgb(color: Oklch) -> tuple[float, float, float]:
    lightness, chroma, hue = color
    a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
    lc = lightness + 0.3963377774 * a + 0.2158037573 * b
    mc = lightness - 0.1055613458 * a - 0.0638541728 * b
    sc = lightness - 0.0894841775 * a - 1.2914855480 * b
    lc, mc, sc = lc**3, mc**3, sc**3
    return (
        4.0767416621 * lc - 3.3077115913 * mc + 0.2309699292 * sc,
        -1.2684380046 * lc + 2.6097574011 * mc - 0.3413193965 * sc,
        -0.0041960863 * lc - 0.7034186147 * mc + 1.7076147010 * sc,
    )


def from_oklch(color: Oklch) -> str:
    """Hex for an OKLCH colour. Out-of-gamut colours keep their lightness and hue and lose chroma."""
    lightness, chroma, hue = max(0.0, min(1.0, color[0])), max(0.0, color[1]), color[2]
    low, high = 0.0, chroma
    if any(not -1e-4 <= c <= 1 + 1e-4 for c in _linear_rgb((lightness, high, hue))):
        for _ in range(24):
            mid = (low + high) / 2
            if all(-1e-4 <= c <= 1 + 1e-4 for c in _linear_rgb((lightness, mid, hue))):
                low = mid
            else:
                high = mid
        chroma = low
    return _hex(*(_from_linear(c) for c in _linear_rgb((lightness, chroma, hue))))


# --------------------------------------------------------------------------- contrast


def luminance(hex_color: str) -> float:
    r, g, b = (_to_linear(c) for c in _rgb(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def on_color(background: str) -> str:
    """White or near-black text, whichever reads better on `background`."""
    return "#ffffff" if contrast("#ffffff", background) >= contrast("#14161c", background) else "#14161c"


def mix(a: str, b: str, amount: float) -> str:
    """`a` with `amount` (0 to 1) of `b`, in Oklab, like CSS `color-mix(in oklab, a, b amount)`."""
    la, ca, ha = to_oklch(a)
    lb, cb, hb = to_oklch(b)
    xa, ya = ca * math.cos(math.radians(ha)), ca * math.sin(math.radians(ha))
    xb, yb = cb * math.cos(math.radians(hb)), cb * math.sin(math.radians(hb))
    lightness = la + (lb - la) * amount
    x, y = xa + (xb - xa) * amount, ya + (yb - ya) * amount
    return from_oklch((lightness, math.hypot(x, y), math.degrees(math.atan2(y, x)) % 360))


def readable(foreground: str, background: str, ratio: float) -> str:
    """`foreground` with its lightness moved (away from the background's) just enough to reach `ratio`.
    Hue and chroma are kept, so it's the same colour, lighter or darker."""
    if contrast(foreground, background) >= ratio:
        return foreground
    lightness, chroma, hue = to_oklch(foreground)
    direction = 1.0 if to_oklch(background)[0] < 0.5 else -1.0
    best = foreground
    for step in range(1, 101):
        candidate = from_oklch((lightness + direction * step * 0.01, chroma, hue))
        best = candidate
        if contrast(candidate, background) >= ratio:
            break
    return best


# --------------------------------------------------------------------------- the colour set

# The colours a brand chooses; the rest are worked out from them.
CHOSEN = ("bg", "text", "accent", "accent-2")
FINE_TUNE = ("muted", "surface", "border")
ALL = (*CHOSEN, *FINE_TUNE, "accent-text", "on-accent", "ink", "paper")


def complete(chosen: Mapping[str, str]) -> dict[str, str]:
    """Every colour a section can use, from the chosen ones (anything given is kept as it is)."""
    bg, text, accent = chosen["bg"], chosen["text"], chosen["accent"]
    out = dict(chosen)
    out.setdefault("accent-2", accent)
    out.setdefault("muted", readable(mix(text, bg, 0.38), bg, 4.5))
    out.setdefault("surface", mix(bg, text, 0.05))
    out.setdefault("border", mix(bg, text, 0.14))
    out.setdefault("accent-text", readable(mix(accent, text, 0.2), bg, 4.5))
    out.setdefault("on-accent", on_color(accent))
    # The darker and the lighter of background and text, whichever mode: for text over photos
    # (paper on an ink shade reads well in light and dark mode alike).
    dark_first = luminance(bg) < luminance(text)
    out["ink"], out["paper"] = (bg, text) if dark_first else (text, bg)
    return out


def dark_from(light: Mapping[str, str]) -> dict[str, str]:
    """The dark set made from the light one: lightness turned over, hue kept, contrast checked.
    Only the chosen colours (and muted, when the light set chose it) are made; the rest are worked
    out from them as for light."""
    bg_l, bg_c, bg_h = to_oklch(light["bg"])
    text_l, text_c, text_h = to_oklch(light["text"])
    bg = from_oklch((min(0.2, bg_l), min(bg_c, 0.035), bg_h if bg_c > 0.005 else text_h))
    text = readable(from_oklch((max(0.93, text_l), min(text_c, 0.02), text_h)), bg, 7.0)

    def accent(color: str) -> str:
        lightness, chroma, hue = to_oklch(color)
        if chroma < 0.02 and lightness < 0.35:
            # A near-black accent (a monochrome brand's buttons) turns near-white, like the text,
            # rather than a middling grey.
            return text
        return readable(from_oklch((min(0.82, max(lightness, 0.7)), chroma, hue)), bg, 4.5)

    out = {"bg": bg, "text": text, "accent": accent(light["accent"])}
    if "accent-2" in light:
        out["accent-2"] = accent(light["accent-2"])
    if "muted" in light:
        _, chroma, hue = to_oklch(light["muted"])
        out["muted"] = readable(from_oklch((0.74, min(chroma, 0.03), hue)), bg, 4.5)
    return out


# The pairs that must read well, with the ratio they need (WCAG AA: 4.5 for text, 3 for large
# shapes such as buttons against the page).
CHECKS: tuple[tuple[str, str, float, str], ...] = (
    ("text", "bg", 4.5, "Text on the background"),
    ("muted", "bg", 4.5, "Muted text on the background"),
    ("accent-text", "bg", 4.5, "Links on the background"),
    ("on-accent", "accent", 4.5, "Button text on the accent"),
    ("accent", "bg", 3.0, "Buttons against the background"),
)


def contrast_report(colors: Mapping[str, str], chosen: Mapping[str, str]) -> list[dict[str, Any]]:
    """Every check that fails, with a fix: the colour to change and a value that passes. The fix
    changes a colour the brand chose (text, accent…), never one that was worked out."""
    problems = []
    for fg, bg, ratio, label in CHECKS:
        got = contrast(colors[fg], colors[bg])
        if got >= ratio:
            continue
        # Fix the chosen colour behind the pair: muted/accent-text/on-accent come from text/accent.
        target = {"accent-text": "accent", "on-accent": "accent"}.get(fg, fg)
        if target not in chosen:
            target = "text" if fg == "muted" else target
        against = colors["bg"]
        if fg == "on-accent":
            # Darken or lighten the accent until white or near-black text reads on it.
            fixed = readable(colors["accent"], colors["on-accent"], ratio)
        else:
            fixed = readable(colors[target], against, ratio)
        problems.append(
            {
                "check": label,
                "ratio": round(got, 2),
                "needs": ratio,
                "color": target,
                "suggestion": fixed,
            }
        )
    return problems


# --------------------------------------------------------------------------- presets

_PLAIN_STYLE = {
    "headings": "semibold", "tracking": "normal", "labels": "accent", "cards": "outlined",
    "images": "brand", "icons": "circle", "feature": "light", "motion": "none",
}  # fmt: skip

# The Studio brands: calm, modern and monochrome, after the sites made with Ycode. Each sets every
# style setting too, so one click gives the whole look. Studio Ink is the suggested start.
_STUDIO: tuple[dict[str, Any], ...] = (
    {
        "id": "studio-ink",
        "name": "Studio Ink",
        "about": "Dark gradient hero, extra-bold headings, outlined cards, a cool blue accent",
        "colors": {"bg": "#FFFFFF", "text": "#0E1014", "accent": "#0E1014", "accent-2": "#3B5BDB",
                   "muted": "#4B5260", "surface": "#F6F7F9", "border": "#DADDE3"},
        "fonts": {"heading": "Manrope", "body": "Inter"},
        "radius": "12px",
        "buttons": "rounded",
        "style": {"headings": "heavy", "tracking": "tighter", "labels": "second", "cards": "outlined",
                  "images": "soft", "icons": "tinted", "feature": "dark", "motion": "rise"},
    },
    {
        "id": "studio-mono",
        "name": "Studio Mono",
        "about": "Neutral greys, bold tight headings, filled cards, icons in chips",
        "colors": {"bg": "#FFFFFF", "text": "#09090B", "accent": "#18181B",
                   "muted": "#52525B", "surface": "#F4F4F5", "border": "#E4E4E7"},
        "fonts": {"heading": "Inter", "body": "Inter"},
        "radius": "14px",
        "buttons": "rounded",
        "style": {"headings": "bold", "tracking": "tighter", "labels": "muted", "cards": "filled",
                  "images": "rounded", "icons": "neutral", "feature": "light", "motion": "fade"},
    },
    {
        "id": "studio-stone",
        "name": "Studio Stone",
        "about": "Warm stone, softer and rounder, pill buttons, rust labels",
        "colors": {"bg": "#FAF9F6", "text": "#1C1B19", "accent": "#1C1B19", "accent-2": "#8A3F22",
                   "muted": "#5C5850", "surface": "#F0EDE7", "border": "#E3DFD6"},
        "fonts": {"heading": "Inter Tight", "body": "Inter"},
        "radius": "18px",
        "buttons": "pill",
        "style": {"headings": "semibold", "tracking": "tight", "labels": "second", "cards": "filled",
                  "images": "rounded", "icons": "neutral", "feature": "light", "motion": "rise"},
    },
)  # fmt: skip

_CLASSIC: tuple[dict[str, Any], ...] = (
    {
        "id": "clay",
        "name": "Clay",
        "colors": {"bg": "#F4EFE6", "text": "#1E2430", "accent": "#A34D26"},
        "fonts": {"heading": "Fraunces", "body": "Inter"},
        "radius": "12px",
        "buttons": "rounded",
    },
    {
        "id": "harbour",
        "name": "Harbour",
        "colors": {"bg": "#F5F7FA", "text": "#16202E", "accent": "#1F5FBF", "accent-2": "#0F8A7E"},
        "fonts": {"heading": "Manrope", "body": "Inter"},
        "radius": "10px",
        "buttons": "pill",
    },
    {
        "id": "fern",
        "name": "Fern",
        "colors": {"bg": "#F3F5EF", "text": "#1C2419", "accent": "#3D7A3A", "accent-2": "#B8862B"},
        "fonts": {"heading": "Lora", "body": "Work Sans"},
        "radius": "8px",
        "buttons": "rounded",
    },
    {
        "id": "graphite",
        "name": "Graphite",
        "colors": {"bg": "#FFFFFF", "text": "#111318", "accent": "#111318", "accent-2": "#E5484D"},
        "fonts": {"heading": "Inter", "body": "Inter"},
        "radius": "4px",
        "buttons": "square",
    },
    {
        "id": "plum",
        "name": "Plum",
        "colors": {"bg": "#FAF6F8", "text": "#24182A", "accent": "#7B3F8C", "accent-2": "#D4776A"},
        "fonts": {"heading": "Playfair Display", "body": "DM Sans"},
        "radius": "14px",
        "buttons": "pill",
    },
    {
        "id": "night",
        "name": "Night sky",
        "colors": {"bg": "#F2F1EE", "text": "#141B2D", "accent": "#2F4A8A", "accent-2": "#C8962E"},
        "fonts": {"heading": "Gelasio", "body": "DM Sans"},
        "radius": "12px",
        "buttons": "rounded",
    },
)

PRESETS: tuple[dict[str, Any], ...] = (
    *_STUDIO,
    *({**p, "style": _PLAIN_STYLE} for p in _CLASSIC),
)
