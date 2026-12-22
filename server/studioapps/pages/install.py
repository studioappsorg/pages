"""The Owner area's settings for the whole install (0.38), for Pages on its own: the business, how
its email goes out, who the emails are from, and what's happened (Owner > Activity). Behind
StudioHub none of this is used: the hub has its own.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .db import connect, now

EVENTS_KEPT = 5000
Web = Annotated[str, Field(max_length=500, pattern=r"^(https?://\S+)?$")]
Address = Annotated[str, Field(max_length=254, pattern=r"^([^@\s<>\"]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+)?$")]


class _Group(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PostalAddress(_Group):
    line1: Annotated[str, Field(max_length=200)] = ""
    line2: Annotated[str, Field(max_length=200)] = ""
    city: Annotated[str, Field(max_length=100)] = ""
    region: Annotated[str, Field(max_length=100)] = ""
    postcode: Annotated[str, Field(max_length=20)] = ""


class Business(_Group):
    name: Annotated[str, Field(max_length=120)] = ""
    accent: Annotated[str, Field(max_length=7, pattern=r"^(#[0-9a-fA-F]{6})?$")] = ""
    email_footer: Annotated[str, Field(max_length=1000)] = ""
    address: PostalAddress = Field(default_factory=PostalAddress)
    terms_url: Web = ""
    privacy_url: Web = ""


class Sending(_Group):
    """The mail server Pages' own email goes through, and any site's without one of its own."""

    host: Annotated[str, Field(max_length=253, pattern=r"^[A-Za-z0-9.-]*$")] = ""
    port: Annotated[int, Field(ge=1, le=65535)] = 587
    security: Literal["starttls", "ssl", "none"] = "starttls"
    username: Annotated[str, Field(max_length=200)] = ""
    password: Annotated[str, Field(max_length=2000)] = ""
    """Encrypted with the install's own key, as sites' are."""
    sender: Address = ""

    @property
    def configured(self) -> bool:
        return bool(self.host and self.sender)


class EmailLook(_Group):
    sender_name: Annotated[str, Field(max_length=80, pattern=r"^[^\r\n]*$")] = ""
    reply_to: Address = ""


def read[G: _Group](conn: sqlite3.Connection, key: str, kind: type[G]) -> G:
    row = conn.execute("SELECT value FROM install_settings WHERE key = ?", (key,)).fetchone()
    return kind.model_validate(json.loads(row["value"])) if row else kind()


def write(conn: sqlite3.Connection, key: str, value: _Group) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO install_settings (key, value, updated_at) VALUES (?, ?, ?)",
        (key, value.model_dump_json(), now()),
    )


def business(conn: sqlite3.Connection) -> Business:
    return read(conn, "business", Business)


def sending(conn: sqlite3.Connection) -> Sending:
    return read(conn, "sending", Sending)


def email_look(conn: sqlite3.Connection) -> EmailLook:
    return read(conn, "email_look", EmailLook)


def sending_for_sites(data_root: Path) -> Sending:
    """The install's mail server, for a site without its own (whose code has only the data folder)."""
    database = data_root / "pages.db"
    if not database.is_file():
        return Sending()
    conn = connect(database)
    try:
        return sending(conn)
    finally:
        conn.close()


def event(conn: sqlite3.Connection, kind: str, text: str) -> None:
    conn.execute("INSERT INTO events (kind, text, created_at) VALUES (?, ?, ?)", (kind, text[:300], now()))
    conn.execute("DELETE FROM events WHERE id <= (SELECT MAX(id) FROM events) - ?", (EVENTS_KEPT,))


def events(conn: sqlite3.Connection, limit: int, offset: int) -> dict[str, Any]:
    total = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    rows = conn.execute(
        "SELECT kind, text, created_at FROM events ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)
    ).fetchall()
    return {"data": [dict(r) for r in rows], "total": int(total)}
