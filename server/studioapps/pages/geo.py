"""
Pages ·
server/studioapps/pages/geo.py

Roughly where a visitor is (country, region, city) from their address, for detailed visits
(tracking.py). Uses DB-IP's free "IP to City Lite" database (CC BY 4.0: the Visits screen credits
DB-IP), downloaded into <data>/geo/ (PAGES_GEO_DIR) the first time a site needs it and again each month. Until
it's there, or if downloading is turned off (PAGES_GEO_DOWNLOAD=off), locations are blank.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import contextlib
import gzip
import ipaddress
import logging
import shutil
import threading
import time
import urllib.request
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

log = logging.getLogger("pages")

FILE = "dbip-city-lite.mmdb"
URL = "https://download.db-ip.com/free/dbip-city-lite-{month}.mmdb.gz"
REFRESH_DAYS = 35
RETRY_SECONDS = 6 * 3600

Place = dict[str, str]
BLANK: Place = {"country_code": "", "country": "", "region": "", "city": ""}

_lock = threading.Lock()
_readers: dict[Path, tuple[float, Any]] = {}
_tried: dict[Path, float] = {}
_busy: set[Path] = set()


def path(folder: Path) -> Path:
    return folder / FILE


def _reader(file: Path) -> Any:
    try:
        stamp = file.stat().st_mtime
    except OSError:
        return None
    with _lock:
        cached = _readers.get(file)
        if cached is not None and cached[0] == stamp:
            return cached[1]
    try:
        import maxminddb

        reader = maxminddb.open_database(str(file))
    except Exception:  # a broken or half-written file: no locations until it's replaced
        log.warning("Couldn't open the location database %s", file, exc_info=True)
        return None
    with _lock:
        old = _readers.get(file)
        _readers[file] = (stamp, reader)
    if old is not None:
        with contextlib.suppress(Exception):
            old[1].close()
    return reader


def _name(record: dict[str, Any], key: str) -> str:
    names = (record.get(key) or {}).get("names") or {}
    return str(names.get("en") or next(iter(names.values()), "")) if isinstance(names, dict) else ""


def locate(folder: Path, address: str) -> Place:
    """Where `address` is, or blanks: for private addresses, unknown ones, or without the database."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return dict(BLANK)
    if not ip.is_global:
        return dict(BLANK)
    reader = _reader(path(folder))
    if reader is None:
        return dict(BLANK)
    try:
        record = reader.get(str(ip)) or {}
    except Exception:
        return dict(BLANK)
    subdivisions = record.get("subdivisions") or []
    return {
        "country_code": str((record.get("country") or {}).get("iso_code") or "")[:2],
        "country": _name(record, "country")[:80],
        "region": _first_name(subdivisions)[:80],
        "city": _name(record, "city")[:80],
    }


def _first_name(subdivisions: list[Any]) -> str:
    if not subdivisions or not isinstance(subdivisions[0], dict):
        return ""
    names = subdivisions[0].get("names") or {}
    return str(names.get("en") or next(iter(names.values()), "")) if isinstance(names, dict) else ""


def _months(today: date) -> list[str]:
    this = today.strftime("%Y-%m")
    last = date(today.year - 1, 12, 1) if today.month == 1 else date(today.year, today.month - 1, 1)
    return [this, last.strftime("%Y-%m")]  # early in a month the new file may not be out yet


def _fetch(url: str, to: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "StudioApps-Pages"})
    with urllib.request.urlopen(request, timeout=120) as response, to.open("wb") as out:
        shutil.copyfileobj(response, out)


def download(folder: Path, fetch: Callable[[str, Path], None] = _fetch, today: date | None = None) -> bool:
    """Fetch this month's database (or last month's) into `folder`. True when it's in place."""
    target = path(folder)
    target.parent.mkdir(parents=True, exist_ok=True)
    packed = target.with_suffix(".mmdb.gz.part")
    unpacked = target.with_suffix(".mmdb.part")
    for month in _months(today or datetime.now(UTC).date()):
        try:
            fetch(URL.format(month=month), packed)
            with gzip.open(packed, "rb") as src, unpacked.open("wb") as out:
                shutil.copyfileobj(src, out)
            import maxminddb

            maxminddb.open_database(str(unpacked)).close()  # check it before it replaces the old one
            unpacked.replace(target)
            log.info("Updated the location database (DB-IP, %s)", month)
            return True
        except Exception:
            log.warning("Couldn't download the location database for %s", month, exc_info=True)
        finally:
            packed.unlink(missing_ok=True)
            unpacked.unlink(missing_ok=True)
    return False


def needed(folder: Path, now: float | None = None) -> bool:
    """Whether the database is missing or over a month old (and not tried in the last 6 hours)."""
    moment = now or time.time()
    target = path(folder)
    if moment - _tried.get(target, 0.0) < RETRY_SECONDS:
        return False
    try:
        return moment - target.stat().st_mtime > REFRESH_DAYS * 86400
    except OSError:
        return True


def keep_fresh(folder: Path, enabled: bool = True) -> None:
    """Download the database in the background when it's missing or old. Cheap to call often."""
    if not enabled or not needed(folder):
        return
    target = path(folder)
    with _lock:
        if target in _busy:
            return
        _busy.add(target)
        _tried[target] = time.time()

    def run() -> None:
        try:
            download(folder)
        finally:
            with _lock:
                _busy.discard(target)

    threading.Thread(target=run, name="geo-download", daemon=True).start()
