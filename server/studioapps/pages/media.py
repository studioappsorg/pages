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
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

from .db import now, transaction
from .ids import new_id
from .sites import NotFound

MAX_UPLOAD = 20 * 1024 * 1024
MAX_FILE = 100 * 1024 * 1024  # PDFs and videos
MAX_PIXELS = 40_000_000  # refuse decompression bombs
MAX_WIDTH = 2400
WIDTHS = (480, 960, 1600)
ACCEPTED = {"JPEG", "PNG", "WEBP", "GIF", "AVIF"}
FILE_KINDS = {"pdf": "application/pdf", "mp4": "video/mp4", "webm": "video/webm"}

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
    pages: int | None = None


def _file_kind(data: bytes) -> str | None:
    """What a file really is, from its first bytes (never from its name)."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data[4:8] == b"ftyp":
        return "mp4"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    return None


def store_file(folder: Path, data: bytes) -> Stored:
    """Save a PDF or video as it is (in media/files/), after checking what it really is."""
    kind = _file_kind(data)
    if kind is None:
        raise MediaError("Use an image, a PDF, or an MP4 or WebM video.")
    if len(data) > MAX_FILE:
        raise MediaError("That file is over 100 MB.")
    pages = None
    if kind == "pdf":
        try:
            from pypdf import PdfReader

            pages = len(PdfReader(io.BytesIO(data)).pages)
        except Exception as exc:
            raise MediaError("That PDF couldn't be read. Try saving it again from the program that made it.") from exc
    files = folder / "files"
    files.mkdir(parents=True, exist_ok=True)
    media_id = new_id("med")
    path = files / f"{media_id}.{kind}"
    path.write_bytes(data)
    return Stored(media_id, f"media/files/{path.name}", FILE_KINDS[kind], 0, 0, len(data), [], pages)


def store_any(folder: Path, filename: str, data: bytes) -> Stored:
    """An image, or else a PDF or video."""
    if _file_kind(data) is not None:
        return store_file(folder, data)
    return store_upload(folder, filename, data)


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
        raise MediaError("That isn't an image Pages can use (JPEG, PNG, WebP, GIF or AVIF).") from exc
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


def add(conn: sqlite3.Connection, stored: Stored, name: str, alt: str = "", folder: str | None = None) -> None:
    with transaction(conn):
        conn.execute(
            "INSERT INTO media (id, path, mime, width, height, alt, name, size, variants, created_at, pages, folder_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (stored.id, stored.path, stored.mime, stored.width, stored.height, alt[:300], _clean_name(name),
             stored.size, json.dumps(stored.variants), now(), stored.pages, folder or None),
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
        "pages": row["pages"],
        "folder": row["folder_id"],
        "kind": "image"
        if row["mime"].startswith("image/")
        else "video"
        if row["mime"].startswith("video/")
        else "file",
    }


def list_media(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [_row(r) for r in conn.execute("SELECT * FROM media ORDER BY created_at DESC, id")]


def get(conn: sqlite3.Connection, media_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM media WHERE id = ?", (media_id,)).fetchone()
    if row is None:
        raise NotFound(media_id)
    return _row(row)


def update(
    conn: sqlite3.Connection, media_id: str, alt: str | None, name: str | None, folder: str | None = None
) -> dict[str, Any]:
    """Change what's given. `folder` is a folder's id, or "" for the top of the library."""
    with transaction(conn):
        get(conn, media_id)
        if alt is not None:
            conn.execute("UPDATE media SET alt = ? WHERE id = ?", (alt.strip()[:300], media_id))
        if name is not None:
            conn.execute("UPDATE media SET name = ? WHERE id = ?", (_clean_name(name), media_id))
        if folder is not None:
            if folder:
                get_folder(conn, folder)
            conn.execute("UPDATE media SET folder_id = ? WHERE id = ?", (folder or None, media_id))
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
    for row in conn.execute(
        "SELECT m.name FROM dark_images d LEFT JOIN media m ON m.path = d.image WHERE d.dark = ?", (media_path,)
    ):
        found.append({"id": "", "title": f"Dark version of {row['name'] or 'another image'}", "slug": ""})
    return found


def delete(conn: sqlite3.Connection, folder: Path, media_id: str) -> None:
    with transaction(conn):
        item = get(conn, media_id)
        conn.execute("DELETE FROM media WHERE id = ?", (media_id,))
        conn.execute("DELETE FROM dark_images WHERE image = ? OR dark = ?", (item["path"], item["path"]))
    for path in [item["path"], *(v["path"] for v in item["variants"])]:
        (folder.parent / path).unlink(missing_ok=True)


# --------------------------------------------------------------------------- dark versions

_ADDRESS = re.compile(r"^(?:(?:media|assets)/[A-Za-z0-9][A-Za-z0-9._/ -]{0,300}|https?://[^\s\"'<>]{1,2000})$")


def dark_images(conn: sqlite3.Connection) -> dict[str, str]:
    """Each image that has a version for dark mode, and that version."""
    return {r["image"]: r["dark"] for r in conn.execute("SELECT image, dark FROM dark_images ORDER BY image")}


def set_dark_image(conn: sqlite3.Connection, image: str, dark: str) -> None:
    """Give an image a dark version, or take it away (`dark` "")."""
    with transaction(conn):
        for path in filter(None, (image, dark)):
            if not _ADDRESS.match(path) or ".." in path:
                raise MediaError("Choose an image from Media, or use an https address.")
        if image == dark:
            raise MediaError("Choose a different image for dark mode.")
        if not dark:
            conn.execute("DELETE FROM dark_images WHERE image = ?", (image,))
            return
        if dark.startswith("media/"):
            row = conn.execute("SELECT mime FROM media WHERE path = ?", (dark,)).fetchone()
            if row is None or not row["mime"].startswith("image/"):
                raise MediaError("That image isn't in Media any more.")
        conn.execute("INSERT OR REPLACE INTO dark_images (image, dark) VALUES (?, ?)", (image, dark))


def add_dark_images(conn: sqlite3.Connection, pairs: Mapping[str, str]) -> None:
    """A template's own pairs, into a site (one the site already has is kept)."""
    conn.executemany("INSERT OR IGNORE INTO dark_images (image, dark) VALUES (?, ?)", list(pairs.items()))


# --------------------------------------------------------------------------- folders

MAX_DEPTH = 6
MAX_FOLDERS = 500


def _folder(row: sqlite3.Row) -> dict[str, Any]:
    return {"id": row["id"], "name": row["name"], "parent": row["parent_id"]}


def list_folders(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [_folder(r) for r in conn.execute("SELECT * FROM media_folders ORDER BY name COLLATE NOCASE, id")]


def get_folder(conn: sqlite3.Connection, folder_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM media_folders WHERE id = ?", (folder_id,)).fetchone()
    if row is None:
        raise NotFound(folder_id)
    return _folder(row)


def _folder_name(name: str) -> str:
    clean = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f/\\]+", " ", name)).strip()[:80]
    if not clean:
        raise MediaError("Give the folder a name.")
    return clean


def _above(folders: dict[str, dict[str, Any]], folder_id: str | None) -> list[str]:
    """A folder and the ones it's in, innermost first."""
    chain: list[str] = []
    while folder_id and folder_id in folders and folder_id not in chain:
        chain.append(folder_id)
        folder_id = folders[folder_id]["parent"]
    return chain


def _same_name(folders: dict[str, dict[str, Any]], name: str, parent: str | None, but: str = "") -> bool:
    return any(
        f["id"] != but and f["parent"] == parent and f["name"].casefold() == name.casefold() for f in folders.values()
    )


def create_folder(conn: sqlite3.Connection, name: str, parent: str | None) -> dict[str, Any]:
    clean, parent = _folder_name(name), parent or None
    with transaction(conn):
        folders = {f["id"]: f for f in list_folders(conn)}
        if parent and parent not in folders:
            raise NotFound(parent)
        if len(folders) >= MAX_FOLDERS:
            raise MediaError(f"A site can have up to {MAX_FOLDERS} folders.")
        if len(_above(folders, parent)) >= MAX_DEPTH:
            raise MediaError(f"Folders can go {MAX_DEPTH} deep.")
        if _same_name(folders, clean, parent):
            raise MediaError(f"There's already a folder called {clean} here.")
        folder_id = new_id("fol")
        conn.execute(
            "INSERT INTO media_folders (id, name, parent_id, created_at) VALUES (?, ?, ?, ?)",
            (folder_id, clean, parent, now()),
        )
    return get_folder(conn, folder_id)


def update_folder(conn: sqlite3.Connection, folder_id: str, name: str | None, parent: str | None) -> dict[str, Any]:
    """Rename a folder, or move it (`parent` "" is the top of the library)."""
    with transaction(conn):
        folder = get_folder(conn, folder_id)
        folders = {f["id"]: f for f in list_folders(conn)}
        clean = _folder_name(name) if name is not None else folder["name"]
        to = folder["parent"] if parent is None else parent or None
        if to and to not in folders:
            raise NotFound(to)
        if folder_id in _above(folders, to):
            raise MediaError("A folder can't go inside itself.")
        below = max(
            len(chain) - chain.index(folder_id) for f in folders if folder_id in (chain := _above(folders, f)[::-1])
        )
        if len(_above(folders, to)) + below > MAX_DEPTH:
            raise MediaError(f"Folders can go {MAX_DEPTH} deep.")
        if _same_name(folders, clean, to, but=folder_id):
            raise MediaError(f"There's already a folder called {clean} there.")
        conn.execute("UPDATE media_folders SET name = ?, parent_id = ? WHERE id = ?", (clean, to, folder_id))
    return get_folder(conn, folder_id)


def delete_folder(conn: sqlite3.Connection, folder_id: str) -> None:
    """Remove a folder. What's in it moves to the folder above, so no file is ever lost this way."""
    with transaction(conn):
        parent = get_folder(conn, folder_id)["parent"]
        conn.execute("UPDATE media SET folder_id = ? WHERE folder_id = ?", (parent, folder_id))
        inside = [f for f in list_folders(conn) if f["parent"] == folder_id]
        for f in inside:
            folders = {g["id"]: g for g in list_folders(conn)}
            name, n = f["name"], 2
            while _same_name(folders, name, parent, but=folder_id):
                name, n = f"{f['name']} {n}", n + 1
            conn.execute("UPDATE media_folders SET name = ?, parent_id = ? WHERE id = ?", (name, parent, f["id"]))
        conn.execute("DELETE FROM media_folders WHERE id = ?", (folder_id,))
