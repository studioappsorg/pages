"""Backing up and restoring everything: one .tar.gz of the data folder.

Databases are copied with SQLite's online backup, so a backup taken while the app is running is
consistent. Everything else (media, templates, published files, the domain registry) is copied
as it is. The server's `publishstudio backup` runs this inside the container, daily.

Restoring replaces the data folder's contents with the backup's. It's done with the app stopped
(the server's `publishstudio restore` stops it first), after checking every name in the archive.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from . import __version__

MARKER = "publishstudio-backup.json"
_SKIP_DIRS = {"backups"}
_SKIP_SUFFIXES = ("-wal", "-shm", "-journal")


class BackupError(Exception):
    pass


def _is_database(path: Path) -> bool:
    if path.suffix != ".db":
        return False
    with open(path, "rb") as handle:
        return handle.read(16) == b"SQLite format 3\x00"


def _copy_database(source: Path, work: Path) -> bytes:
    """A consistent copy of a live database, as bytes (made in `work`, on the same disk)."""
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        target = Path(tmp) / "copy.db"
        src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        return target.read_bytes()


def create(data_dir: Path, target: Path) -> dict[str, int]:
    """Write a backup of `data_dir` to `target` (a .tar.gz). Returns what it holds."""
    data_dir = data_dir.resolve()
    if not data_dir.is_dir():
        raise BackupError(f"There's no data folder at {data_dir}.")
    target.parent.mkdir(parents=True, exist_ok=True)
    counts = {"databases": 0, "files": 0}
    partial = target.with_name(f".{target.name}.partial")
    with tarfile.open(partial, "w:gz") as tar:
        marker = json.dumps({"app": "publishstudio", "version": __version__,
                             "created": datetime.now(UTC).isoformat(timespec="seconds")}).encode()  # fmt: skip
        _add_bytes(tar, MARKER, marker)
        for root, dirs, files in os.walk(data_dir):
            here = Path(root)
            rel_dir = here.relative_to(data_dir)
            dirs[:] = sorted(
                d
                for d in dirs
                if not (rel_dir == Path(".") and d in _SKIP_DIRS) and not d.startswith((".incoming", ".restoring-"))
            )
            for name in sorted(files):
                path = here / name
                rel = (rel_dir / name).as_posix()
                if name.endswith(_SKIP_SUFFIXES) or path.is_symlink() or path == partial or name == ".lock":
                    continue
                if _is_database(path):
                    _add_bytes(tar, f"data/{rel}", _copy_database(path, target.parent))
                    counts["databases"] += 1
                else:
                    tar.add(path, arcname=f"data/{rel}", recursive=False)
                    counts["files"] += 1
    os.chmod(partial, 0o600)
    os.replace(partial, target)
    return counts


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = 0o600
    info.mtime = int(datetime.now(UTC).timestamp())
    tar.addfile(info, io.BytesIO(data))


def _safe_members(tar: tarfile.TarFile) -> list[tarfile.TarInfo]:
    members = tar.getmembers()
    names = {m.name for m in members}
    if MARKER not in names:
        raise BackupError("That isn't a PublishStudio backup.")
    for m in members:
        path = PurePosixPath(m.name)
        if m.name == MARKER:
            continue
        if path.is_absolute() or ".." in path.parts or path.parts[:1] != ("data",):
            raise BackupError(f"The backup has an unsafe name in it: {m.name}")
        if not (m.isfile() or m.isdir()):
            raise BackupError(f"The backup has a link or special file in it: {m.name}")
    return members


def restore(archive: Path, data_dir: Path) -> dict[str, str]:
    """Replace the data folder's contents with the backup's (the app must be stopped)."""
    with tarfile.open(archive, "r:gz") as tar:
        members = _safe_members(tar)
        marker = json.loads(tar.extractfile(MARKER).read())  # type: ignore[union-attr]
        data_dir.mkdir(parents=True, exist_ok=True)
        # Unpacked inside the data folder (the only place the app may write), then swapped in.
        with tempfile.TemporaryDirectory(dir=data_dir, prefix=".restoring-") as tmp:
            tar.extractall(tmp, members=[m for m in members if m.name != MARKER], filter="data")
            unpacked = Path(tmp) / "data"
            for child in data_dir.iterdir():
                if child.name in _SKIP_DIRS or child.name.startswith(".restoring-"):
                    continue
                shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
            for child in unpacked.iterdir() if unpacked.is_dir() else []:
                shutil.move(str(child), data_dir / child.name)
    return {"version": str(marker.get("version", "")), "created": str(marker.get("created", ""))}
