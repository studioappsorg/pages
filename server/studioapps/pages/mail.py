"""Sending email (0.19): telling you about messages from a site's Contact form sections.

It goes through the install's mail server (Owner → Email, 0.38), set up once for every site and for
Pages' own email; or through a site's own (its Settings → Email), when it has one. Any SMTP server
works: your host's, or a service such as Amazon SES, Postmark or Mailgun. Passwords are stored
encrypted, like connection keys. Without either, messages are still kept: they wait in Messages.

Behind StudioHub every email goes through the hub instead (StudioHub design §5.3): only "Send
messages to" is needed, and send() hands the message to `POST /_hub/api/apps/pages/accounts/{a}/mail`,
which sends it with the account's sending setup. The mail server settings are kept, unused, for if
the site leaves the hub.
"""

from __future__ import annotations

import json
import re
import smtplib
import sqlite3
import ssl
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import install
from .connections import _decrypt, _encrypt
from .db import now, transaction

if TYPE_CHECKING:
    from .email_design import Rendered

SECURITY = ("starttls", "ssl", "none")
_HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
EMAIL = re.compile(r"^[^@\s<>\"]{1,64}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")


class MailError(ValueError):
    pass


def _raw(conn: sqlite3.Connection) -> dict[str, Any]:
    raw: dict[str, Any] = json.loads(conn.execute("SELECT settings FROM site").fetchone()["settings"] or "{}")
    return raw


def through_hub() -> bool:
    """Behind StudioHub: every email goes through the hub."""
    from . import hooks

    return hooks.HUB is not None


def _data_root(conn: sqlite3.Connection) -> Path:
    from . import hooks

    return hooks._data_root(conn)


def _shared(conn: sqlite3.Connection) -> install.Sending:
    """The install's mail server (Owner → Email), for a site without its own."""
    return install.Sending() if through_hub() else install.sending_for_sites(_data_root(conn))


def read(conn: sqlite3.Connection) -> dict[str, Any]:
    """The settings as the editor shows them (whether a password is kept, never the password)."""
    mail = _raw(conn).get("mail") or {}
    hub, shared = through_hub(), _shared(conn).configured
    ready = bool(mail.get("to") and (hub or shared or mail.get("host")))
    return {
        "host": mail.get("host", ""), "port": mail.get("port", 587), "security": mail.get("security", "starttls"),
        "username": mail.get("username", ""), "hasPassword": bool(mail.get("password")),
        "from": mail.get("from", ""), "to": mail.get("to", ""), "configured": ready, "throughHub": hub,
        "shared": shared,
    }  # fmt: skip


def save(conn: sqlite3.Connection, data_root: Path, value: Any) -> dict[str, Any]:
    """Save the settings; an empty password keeps the one already kept."""
    value = value if isinstance(value, dict) else {}
    host = str(value.get("host") or "").strip()
    if host and not _HOST.match(host):
        raise MailError("The server's name looks like smtp.example.com.")
    try:
        port = int(value.get("port") or 587)
    except (TypeError, ValueError) as exc:
        raise MailError("The port is a number, usually 587.") from exc
    if not 1 <= port <= 65535:
        raise MailError("The port is a number, usually 587.")
    security = str(value.get("security") or "starttls")
    if security not in SECURITY:
        raise MailError("Choose how the connection is secured.")
    sender, to = str(value.get("from") or "").strip(), str(value.get("to") or "").strip()
    for label, address in (("From", sender), ("Send messages to", to)):
        if address and not EMAIL.match(address):
            raise MailError(f"{label}: {address} isn't an email address.")
    if through_hub():  # only where messages go; the mail server settings stay as they were
        with transaction(conn):
            raw = _raw(conn)
            current = raw.get("mail") or {}
            raw["mail"] = {**current, "to": to} if (to or current.get("host")) else {}
            conn.execute("UPDATE site SET settings = ?, updated_at = ?", (json.dumps(raw), now()))
        return read(conn)
    if host and not (sender and to):
        raise MailError("Fill in who it's from and where messages go.")
    with transaction(conn):
        raw = _raw(conn)
        current = raw.get("mail") or {}
        password = str(value.get("password") or "")
        kept = _encrypt(data_root, password) if password else (current.get("password", "") if host else "")
        raw["mail"] = {"host": host, "port": port, "security": security,
                       "username": str(value.get("username") or "").strip()[:200], "password": kept,
                       "from": sender, "to": to} if host else ({"to": to} if to and _shared(conn).configured else {})  # fmt: skip
        conn.execute("UPDATE site SET settings = ?, updated_at = ?", (json.dumps(raw), now()))
    return read(conn)


def send(
    conn: sqlite3.Connection, data_root: Path, *, subject: str, body: str, reply_to: str = "", name: str = "",
    rendered: Rendered | None = None,
) -> None:  # fmt: skip
    """Send an email to the site's address, in the business's look when it's been `rendered`. Raises
    MailError with a reason a person can act on."""
    mail = _raw(conn).get("mail") or {}
    if through_hub():
        if not mail.get("to"):
            raise MailError("Say where messages go (Settings → Email).")
        _to_hub(conn, to=mail["to"], subject=subject[:200], body=body, reply_to=reply_to, name=name[:80])
        return
    own = install.Sending.model_construct(
        host=mail.get("host", ""), port=int(mail.get("port") or 587), security=mail.get("security", "starttls"),
        username=mail.get("username", ""), password=mail.get("password", ""), sender=mail.get("from", ""),
    )  # fmt: skip
    server = own if own.host else _shared(conn)
    if not server.host or not mail.get("to"):
        raise MailError("No mail server is set up (Settings → Email).")
    message = new_message(to=mail["to"], sender=server.sender, name=name or "Website", subject=subject,
                          reply_to=reply_to)  # fmt: skip
    if rendered is None:
        message.set_content(body)
    else:
        from .email_design import fill

        fill(message, rendered)
    transmit(server, data_root, message)


def new_message(*, to: str, sender: str, name: str, subject: str, reply_to: str = "") -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = " ".join(subject.split())[:200]
    message["From"] = formataddr((" ".join(name.split())[:80], sender))
    message["To"] = to
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = make_msgid()
    if reply_to and EMAIL.match(reply_to):
        message["Reply-To"] = reply_to
    return message


def transmit(to: install.Sending, data_root: Path, message: EmailMessage) -> None:
    """Hand a message to a mail server. Raises MailError with a reason a person can act on."""
    try:
        password = _decrypt(data_root, to.password)
    except Exception as exc:
        raise MailError("The mail password can't be read; enter it again in the email settings.") from exc
    try:
        if to.security == "ssl":
            server: smtplib.SMTP = smtplib.SMTP_SSL(to.host, to.port, timeout=20, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(to.host, to.port, timeout=20)
        with server:
            if to.security == "starttls":
                server.starttls(context=ssl.create_default_context())
            if to.username:
                server.login(to.username, password)
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as exc:
        raise MailError("The mail server didn't accept the username and password.") from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise MailError(f"Couldn't send through {to.host}:{to.port} ({exc.__class__.__name__}: {exc}).") from exc


HUB_OPEN: Any = None
"""How messages reach StudioHub: urllib.request.urlopen, or a stand-in in tests."""


def _to_hub(conn: sqlite3.Connection, *, to: str, subject: str, body: str, reply_to: str, name: str) -> None:
    """Hand one message to StudioHub, which sends it with the account's sending setup."""
    import urllib.error
    import urllib.request
    from urllib.parse import quote

    from . import hooks

    assert hooks.HUB is not None
    hub_url, credential, _ = hooks.HUB
    account = hooks._data_root(conn).parent.name  # <hub root>/<account>/pages
    message = {"to": to, "subject": subject, "text": body, "from_name": name or "Website",
               "reply_to": reply_to if reply_to and EMAIL.match(reply_to) else ""}  # fmt: skip
    request = urllib.request.Request(
        f"{hub_url}/_hub/api/apps/pages/accounts/{quote(account)}/mail",
        data=json.dumps(message, ensure_ascii=False).encode(), method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {credential}"},
    )  # fmt: skip
    try:
        with (HUB_OPEN or urllib.request.urlopen)(request, timeout=10) as response:  # the hub's address
            response.read()
    except urllib.error.HTTPError as exc:
        raise MailError(f"StudioHub didn't take the email ({exc.code}).") from exc
    except (OSError, ValueError) as exc:
        raise MailError(f"Couldn't reach StudioHub to send the email ({exc}).") from exc
