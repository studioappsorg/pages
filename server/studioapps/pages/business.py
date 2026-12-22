"""Owner > Business (0.38), for Pages on its own: the business's name, logos, accent colour, email
footer, and the Terms and Privacy links. Shown on the sign-in page and in Pages' own emails; the
websites themselves have their own brand (Design > Brand).

The logos are kept in the main database (backups take it) and served at /p/logo/<name>, an address
that changes with the picture, so nothing shows an old one.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from typing import Any, Literal

from . import __version__, install
from .config import Settings
from .db import now

DEFAULT_ACCENT = "#a34d26"
"""Pages' own rust."""
LOGO_MAX = 1_000_000
LOGO_NAME = re.compile(r"^logo(-dark)?-[0-9a-f]{12}\.(png|jpg|gif|webp)$")
Kind = Literal["light", "dark"]
_TYPES = (
    (b"\x89PNG\r\n\x1a\n", "png", "image/png"),
    (b"\xff\xd8\xff", "jpg", "image/jpeg"),
    (b"GIF87a", "gif", "image/gif"),
    (b"GIF89a", "gif", "image/gif"),
)


class LogoProblem(ValueError):
    """Why a picture can't be the logo, in words."""


def is_light(colour: str) -> bool:
    """Whether a colour is too light for white words on it, or for words in it on white."""
    try:
        r, g, b = (int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5))
    except ValueError:
        return False
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2] > 0.4


def ink(colour: str) -> str:
    """The words' colour on a button of this colour."""
    return "#111827" if is_light(colour) else "#ffffff"


def logo_name(conn: sqlite3.Connection, kind: Kind) -> str:
    """The logo for light or dark backgrounds: its file's name, or ""."""
    pattern = "logo-dark-%" if kind == "dark" else "logo-%"
    row = conn.execute(
        "SELECT name FROM brand_files WHERE name LIKE ? AND (? = 'dark' OR name NOT LIKE 'logo-dark-%')",
        (pattern, kind),
    ).fetchone()
    return str(row["name"]) if row else ""


def logo_url(conn: sqlite3.Connection, settings: Settings, kind: Kind) -> str:
    name = logo_name(conn, kind)
    return f"{settings.base_url}/p/logo/{name}" if name else ""


def logo_file(conn: sqlite3.Connection, name: str) -> sqlite3.Row | None:
    found: sqlite3.Row | None = conn.execute("SELECT type, data FROM brand_files WHERE name = ?", (name,)).fetchone()
    return found


def current(conn: sqlite3.Connection, settings: Settings) -> dict[str, Any]:
    found = install.business(conn)
    return {
        **found.model_dump(),
        "logo": logo_url(conn, settings, "light"),
        "logo_dark": logo_url(conn, settings, "dark"),
        "default_accent": DEFAULT_ACCENT,
    }


def for_sign_in(conn: sqlite3.Connection, settings: Settings) -> dict[str, Any]:
    """What the sign-in page shows before anyone's signed in: public by nature."""
    found = install.business(conn)
    accent = found.accent or DEFAULT_ACCENT
    return {
        "name": found.name,
        "logo": logo_url(conn, settings, "light"),
        "logo_dark": logo_url(conn, settings, "dark"),
        "accent": accent,
        "accent_ink": ink(accent),
        "terms_url": found.terms_url,
        "privacy_url": found.privacy_url,
        "version": __version__,
    }


def footer(conn: sqlite3.Connection) -> tuple[str, ...]:
    """The lines under every email: the owner's own, then the business's name and address."""
    b = install.business(conn)
    a = b.address
    place = ", ".join(p for p in (a.city, a.region, a.postcode) if p)
    lines = "\n".join([b.email_footer, b.name, a.line1, a.line2, place]).splitlines()
    return tuple(line.strip() for line in lines if line.strip())


def _picture(data: bytes) -> tuple[str, str]:
    for magic, ext, mime in _TYPES:
        if data.startswith(magic):
            return ext, mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    raise LogoProblem("Use a PNG, JPEG, GIF or WebP picture. (Most mail apps don't show SVG.)")


def set_logo(conn: sqlite3.Connection, data: bytes, kind: Kind) -> None:
    if not data:
        raise LogoProblem("That file is empty.")
    if len(data) > LOGO_MAX:
        raise LogoProblem("That picture is too big: keep the logo under 1 MB.")
    ext, mime = _picture(data)
    prefix = "logo-dark" if kind == "dark" else "logo"
    remove_logo(conn, kind)
    conn.execute(
        "INSERT INTO brand_files (name, type, data, created_at) VALUES (?, ?, ?, ?)",
        (f"{prefix}-{hashlib.sha256(data).hexdigest()[:12]}.{ext}", mime, data, now()),
    )


def remove_logo(conn: sqlite3.Connection, kind: Kind) -> None:
    conn.execute("DELETE FROM brand_files WHERE name = ?", (logo_name(conn, kind),))
