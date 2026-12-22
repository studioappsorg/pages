"""Contact forms (0.19): messages from a Contact form section, kept in the site and emailed to you.

A visitor's message is posted to the site's own address (`/_ps/form`), checked, kept in Messages and,
when a mail server is set up (Settings → Email), emailed with Reply-To set to the visitor. The visitor
is sent back to the page, where the section shows its thanks (`#sent-<section>`). It needs no
JavaScript.

Spam is kept out without puzzles: a hidden field people never fill in, no more than five messages in
ten minutes from one visitor, and length limits. Like connections, this needs the site to be served
by Pages (its own hosting, or StudioHub).
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import email_design, hooks, mail
from .config import Settings
from .db import connect, now
from .ids import new_id

COMPONENT = "core/contact-form"
FIELDS = {"name": 120, "email": 200, "phone": 40, "subject": 200, "message": 5000}
LIMIT, WINDOW = 5, 600.0
_lock = threading.Lock()
_recent: dict[tuple[str, str], list[float]] = {}
_SECTION = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


@dataclass(frozen=True, slots=True)
class Outcome:
    """Where the visitor goes next: back to the page, at the section's thanks or its error."""

    page: str  # the page's address (/contact)
    anchor: str  # sent-<section> or error-<section>
    stored: str | None = None  # the message's id


def _allowed(site_id: str, client: str) -> bool:
    key, moment = (site_id, client), time.monotonic()
    with _lock:
        recent = [t for t in _recent.get(key, []) if moment - t < WINDOW]
        if len(recent) >= LIMIT:
            _recent[key] = recent
            return False
        _recent[key] = [*recent, moment]
        return True


def _section(conn: sqlite3.Connection, section_id: str) -> tuple[dict[str, Any], str] | None:
    if not _SECTION.match(section_id):
        return None
    row = conn.execute(
        'SELECT s."values", p.slug FROM sections s JOIN pages p ON p.id = s.page_id WHERE s.id = ? AND s.component_id = ?',
        (section_id, COMPONENT),
    ).fetchone()
    return (json.loads(row["values"] or "{}"), str(row["slug"])) if row else None


def receive(conn: sqlite3.Connection, site_id: str, form: Mapping[str, str], client: str) -> Outcome | None:
    """Check and keep a message. None when the form isn't one of the site's."""
    section_id = str(form.get("_section") or "")
    found = _section(conn, section_id)
    if found is None:
        return None
    values, page = found
    sent, failed = Outcome(page, f"sent-{section_id}"), Outcome(page, f"error-{section_id}")
    if str(form.get("website") or "").strip():
        return sent  # the hidden field a person never sees: thank the robot, keep nothing
    wanted = {"email", "message"} | {k for k, on in (("name", "showName"), ("phone", "showPhone"), ("subject", "showSubject"))
                                     if values.get(on, k == "name")}  # fmt: skip
    fields = {k: str(form.get(k) or "").strip()[:limit] for k, limit in FIELDS.items() if k in wanted}
    if not mail.EMAIL.match(fields.get("email", "")) or len(fields.get("message", "")) < 2:
        return failed
    if "name" in wanted and not fields.get("name"):
        return failed
    if not _allowed(site_id, client):
        return failed
    mid = new_id("msg", 12)
    conn.execute(
        "INSERT INTO messages (id, section_id, page_path, fields, received_at) VALUES (?, ?, ?, ?, ?)",
        (mid, section_id, page, json.dumps(fields, ensure_ascii=False), now()),
    )
    return Outcome(page, sent.anchor, mid)


def designed(
    settings: Settings, site_id: str, site_name: str, page: str, fields: Mapping[str, str]
) -> email_design.Rendered:
    """A message as the owner's design for it (Owner → Email designs), in the business's look."""
    labels = (("name", "Name"), ("email", "Email"), ("phone", "Phone"))
    values = {
        "site": site_name,
        "page": page,
        "from": fields.get("name") or fields.get("email") or "Someone",
        "subject": fields.get("subject") or f"A message from {fields.get('name') or fields.get('email')}",
        "details": "\n".join(f"{label}: {fields[key]}" for key, label in labels if fields.get(key)),
        "message": fields.get("message", "").replace("\r\n", "\n"),
        "link": f"{settings.base_url}/messages?site={site_id}",
    }
    conn = connect(settings.main_database)
    try:
        return email_design.render(conn, settings, "message", values, carry_logo=True, called=site_name)
    finally:
        conn.close()


def notify(
    conn: sqlite3.Connection, data_root: Path, message_id: str, site_name: str, site_id: str, settings: Settings
) -> None:
    """Email a kept message, if a mail server is set up, and note how it went."""
    row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    if row is None or not mail.read(conn)["configured"]:
        return
    fields = json.loads(row["fields"])
    lines = [f"{label}: {fields[key]}" for key, label in (("name", "Name"), ("email", "Email"), ("phone", "Phone"),
                                                           ("subject", "Subject")) if fields.get(key)]  # fmt: skip
    body = "\n".join(
        [f"A message from {site_name} ({row['page_path']}):", "", *lines, "", fields.get("message", ""), ""]
    )
    subject = f"[{site_name}] " + (
        fields.get("subject") or f"A message from {fields.get('name') or fields.get('email')}"
    )
    try:
        # Behind StudioHub the hub puts it in its own layout.
        rendered = None if settings.hub else designed(settings, site_id, site_name, row["page_path"], fields)
        mail.send(conn, data_root, subject=rendered.subject if rendered else subject, body=body,
                  reply_to=fields.get("email", ""), name=site_name, rendered=rendered)  # fmt: skip
        outcome = "sent"
    except mail.MailError as exc:
        outcome = str(exc)[:300]
    conn.execute("UPDATE messages SET emailed = ? WHERE id = ?", (outcome, message_id))


def listing(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [
        {"id": r["id"], "section": r["section_id"], "page": r["page_path"], "fields": json.loads(r["fields"]),
         "at": r["received_at"], "read": bool(r["read"]), "emailed": r["emailed"]}
        for r in conn.execute("SELECT * FROM messages ORDER BY received_at DESC LIMIT 1000")
    ]  # fmt: skip


def unread(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM messages WHERE read = 0").fetchone()[0])


def message_data(message_id: str, page: str, fields: dict[str, str]) -> dict[str, Any]:
    """`message.received` (contract 2): what automations see, e.g. `{{event.email}}`."""
    return {
        "message_id": message_id,
        "name": fields.get("name", ""),
        "email": fields.get("email", ""),
        "phone": fields.get("phone", ""),
        "subject": fields.get("subject", ""),
        "message": fields.get("message", ""),
        "fields": fields,
        "page": page,
        "from": fields.get("name") or fields.get("email") or "Someone",
    }


MESSAGE_EXAMPLE: dict[str, Any] = {
    "site": {"id": "site_01JEXAMPLE00", "name": "Acme Bakery"},
    **message_data(
        "msg_01JEXAMPLE00", "/contact",
        {"name": "Sam Lee", "email": "sam@example.com", "phone": "", "message": "Do you do gluten-free cakes?"},
    ),
}  # fmt: skip


def handle(
    database: Path, data_root: Path, site_id: str, form: Mapping[str, str], client: str, settings: Settings
) -> Outcome | None:
    """A posted form, start to finish: keep the message, then email it in the background."""
    conn = connect(database)
    try:
        outcome = receive(conn, site_id, form, client)
        name = str(conn.execute("SELECT name FROM site").fetchone()["name"])
    finally:
        conn.close()
    if outcome is not None and outcome.stored:

        def later() -> None:
            c = connect(database)
            try:
                notify(c, data_root, str(outcome.stored), name, site_id, settings)
                row = c.execute("SELECT fields, page_path FROM messages WHERE id = ?", (outcome.stored,)).fetchone()
                if row is not None:
                    fields = json.loads(row["fields"])
                    data = message_data(str(outcome.stored), row["page_path"], fields)
                    link = f"/messages?site={site_id}"
                    hooks.fire(c, "message", {"message": {"id": outcome.stored, "page": row["page_path"],
                                                          "fields": fields}},
                               contract=(f"message-{outcome.stored}", data, link))  # fmt: skip
                    hooks.tell_hub(c, "message.received", f"message-{outcome.stored}", data, link=link)
            finally:
                c.close()

        threading.Thread(target=later, daemon=True).start()
    return outcome
