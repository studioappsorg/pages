"""The media library: uploading images, and reading them back for pickers and the renderer.

An upload is opened with Pillow (so anything that isn't really an image is refused), turned the
right way up, stripped of its metadata (camera, location), and saved as WebP at no more than
2400 px wide, plus smaller copies at 480, 960 and 1600 px for `srcset`. Animated GIFs are kept
as they are, since re-encoding would lose the animation.

Files live in the site's `media/` folder as `media/<id>.webp` and `media/<id>-<width>.webp`.
"""

from __future__ import annotations

import io
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

from .db import now, transaction
from .ids import new_id
from .sites import NotFound

MAX_UPLOAD = 20 * 1024 * 1024
MAX_PIXELS = 40_000_000  # refuse decompression bombs
MAX_WIDTH = 2400
WIDTHS = (480, 960, 1600)
ACCEPTED = {"JPEG", "PNG", "WEBP", "GIF", "AVIF"}
MEDIA_PATH = re.compile(r"^media/(med_[a-z0-9]+)(?:-\d+)?\.(?:webp|gif)$")

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class MediaError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Stored:
    id: str
    path: str
    mime: str
    width: int
    height: int
    size: int
    variants: list[dict[str, Any]]


def _clean_name(filename: str) -> str:
    stem = Path(filename or "image").stem
    return re.sub(r"\s+", " ", re.sub(r"[^\w .()-]+", "", stem)).strip()[:120] or "image"


def store_upload(folder: Path, filename: str, data: bytes) -> Stored:
    """Check, clean and save one uploaded image into `folder` (the site's media/ folder)."""
    if len(data) > MAX_UPLOAD:
        raise MediaError("That file is over 20 MB. Use a smaller image.")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            kind = probe.format
            probe.verify()
        opened = Image.open(io.BytesIO(data))
        opened.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise MediaError("That isn't an image PublishStudio can use (JPEG, PNG, WebP, GIF or AVIF).") from exc
    if kind not in ACCEPTED:
        raise MediaError("Use a JPEG, PNG, WebP, GIF or AVIF image.")

    folder.mkdir(parents=True, exist_ok=True)
    media_id = new_id("med")
    if kind == "GIF" and getattr(opened, "is_animated", False):
        path = folder / f"{media_id}.gif"
        path.write_bytes(data)  # Pillow already confirmed it's a real GIF
        return Stored(media_id, f"media/{path.name}", "image/gif", opened.width, opened.height, len(data), [])

    image: Image.Image = ImageOps.exif_transpose(opened)
    image = image.convert("RGBA" if image.mode in ("RGBA", "LA", "P") else "RGB")
    if image.width > MAX_WIDTH:
        image = image.resize((MAX_WIDTH, round(image.height * MAX_WIDTH / image.width)), Image.Resampling.LANCZOS)
    main = folder / f"{media_id}.webp"
    image.save(main, "WEBP", quality=82, method=5)  # no exif= argument, so no metadata is written
    variants = []
    for width in WIDTHS:
        if width >= image.width:
            continue
        small = image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS)
        out = folder / f"{media_id}-{width}.webp"
        small.save(out, "WEBP", quality=80, method=5)
        variants.append({"width": width, "path": f"media/{out.name}"})
    return Stored(
        media_id, f"media/{main.name}", "image/webp", image.width, image.height, main.stat().st_size, variants
    )


def add(conn: sqlite3.Connection, stored: Stored, name: str, alt: str = "") -> None:
    with transaction(conn):
        conn.execute(
            "INSERT INTO media (id, path, mime, width, height, alt, name, size, variants, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (stored.id, stored.path, stored.mime, stored.width, stored.height, alt[:300], _clean_name(name),
             stored.size, json.dumps(stored.variants), now()),
        )  # fmt: skip


def _row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "path": row["path"],
        "mime": row["mime"],
        "width": row["width"],
        "height": row["height"],
        "alt": row["alt"],
        "name": row["name"],
        "size": row["size"],
        "variants": json.loads(row["variants"] or "[]"),
        "created_at": row["created_at"],
    }


def list_media(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [_row(r) for r in conn.execute("SELECT * FROM media ORDER BY created_at DESC, id")]


def get(conn: sqlite3.Connection, media_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM media WHERE id = ?", (media_id,)).fetchone()
    if row is None:
        raise NotFound(media_id)
    return _row(row)


def update(conn: sqlite3.Connection, media_id: str, alt: str | None, name: str | None) -> dict[str, Any]:
    with transaction(conn):
        get(conn, media_id)
        if alt is not None:
            conn.execute("UPDATE media SET alt = ? WHERE id = ?", (alt.strip()[:300], media_id))
        if name is not None:
            conn.execute("UPDATE media SET name = ? WHERE id = ?", (_clean_name(name), media_id))
    return get(conn, media_id)


def usage(conn: sqlite3.Connection, media_path: str) -> list[dict[str, str]]:
    """Pages whose sections refer to this image, so deleting it can say what would break."""
    needle = json.dumps(media_path)  # how the path appears inside stored JSON values
    rows = conn.execute(
        "SELECT DISTINCT p.id, p.title, p.slug FROM sections s JOIN pages p ON p.id = s.page_id"
        ' WHERE instr(s."values", ?) > 0 ORDER BY p.sort',
        (needle,),
    ).fetchall()
    found = [{"id": r["id"], "title": r["title"], "slug": r["slug"]} for r in rows]
    site = conn.execute("SELECT globals FROM site").fetchone()
    if site and needle in (site["globals"] or ""):
        found.append({"id": "", "title": "Site settings", "slug": ""})
    return found


def delete(conn: sqlite3.Connection, folder: Path, media_id: str) -> None:
    with transaction(conn):
        item = get(conn, media_id)
        conn.execute("DELETE FROM media WHERE id = ?", (media_id,))
    for path in [item["path"], *(v["path"] for v in item["variants"])]:
        (folder.parent / path).unlink(missing_ok=True)
