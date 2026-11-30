"""SQLite access, transactions and schema migrations.

Two kinds of database:

- the main database (`publishstudio.db`): the list of sites. Migrations in `migrations_main/`.
- one database per site (`sites/<site id>/site.db`): its theme, pages, sections and the rest.
  Migrations in `migrations/`.

Repositories never open transactions themselves. Each write runs inside one `transaction()`,
so a request either fully applies or not at all.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path

from .config import Settings

_MIGRATION_NAME = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")
SITE_ID = re.compile(r"^site_[a-z0-9]{6,32}$")


def now() -> str:
    """Current UTC time as an ISO-8601 string with millisecond precision."""
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def connect(path: Path) -> sqlite3.Connection:
    # Autocommit mode: transactions are explicit via transaction().
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """A write transaction. BEGIN IMMEDIATE takes the write lock up front, so concurrent
    writers wait (busy_timeout) instead of failing part-way through."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


# --------------------------------------------------------------------------- migrations


def _migrations(package: str) -> list[tuple[int, str, str]]:
    found = []
    for entry in resources.files(package).iterdir():
        match = _MIGRATION_NAME.match(entry.name)
        if match:
            found.append((int(match.group(1)), entry.name, entry.read_text(encoding="utf-8")))
    found.sort()
    versions = [v for v, _, _ in found]
    if len(set(versions)) != len(versions):
        raise RuntimeError(f"Two migration files in {package} share a version number")
    return found


def _is_blank(sql: str) -> bool:
    return all(not line.strip() or line.strip().startswith("--") for line in sql.splitlines())


def _statements(script: str) -> Iterator[str]:
    """Split a SQL script into statements (complete_statement copes with semicolons inside
    strings, comments and trigger bodies)."""
    buffer = ""
    for line in script.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            if not _is_blank(buffer):
                yield buffer.strip()
            buffer = ""
    if not _is_blank(buffer):
        raise ValueError("Migration ends with an incomplete statement")


def _backup(conn: sqlite3.Connection, settings: Settings, label: str) -> Path:
    settings.backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    target = settings.backup_dir / f"before-{label}-{stamp}.db"
    dest = sqlite3.connect(target)
    try:
        conn.backup(dest)
    finally:
        dest.close()
    return target


def migrate_database(path: Path, settings: Settings, package: str, label: str) -> list[str]:
    """Apply a database's pending migrations in order, in one transaction, and return their file
    names. An existing database is copied to the backups folder before anything changes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
        pending = [m for m in _migrations(package) if m[0] not in applied]
        if not pending:
            return []
        if applied:
            _backup(conn, settings, f"{label}-migration-{pending[0][0]:03d}")
        with transaction(conn):
            for version, name, sql in pending:
                for statement in _statements(sql):
                    conn.execute(statement)
                conn.execute(
                    "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                    (version, name, now()),
                )
        return [name for _, name, _ in pending]
    finally:
        conn.close()


def site_folder(settings: Settings, site_id: str) -> Path:
    if not SITE_ID.match(site_id):
        raise ValueError(f"Not a site id: {site_id!r}")
    return settings.sites_dir / site_id


def site_database(settings: Settings, site_id: str) -> Path:
    return site_folder(settings, site_id) / "site.db"


def migrate(settings: Settings) -> list[str]:
    """Bring the main database and every site's database up to date."""
    applied = [
        f"main:{n}"
        for n in migrate_database(settings.main_database, settings, "publishstudio.migrations_main", "main")
    ]
    conn = connect(settings.main_database)
    try:
        site_ids = [row["id"] for row in conn.execute("SELECT id FROM sites")]
    finally:
        conn.close()
    for site_id in site_ids:
        applied += [
            f"{site_id}:{n}"
            for n in migrate_database(
                site_database(settings, site_id), settings, "publishstudio.migrations", site_id
            )
        ]
    return applied
