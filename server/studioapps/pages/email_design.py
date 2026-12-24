"""Pages' emails (0.38), each a template the owner can change (Owner > Email designs), as in
AstrologyStudio and Inbox: a subject and a body in a small markup,

    Paragraphs, separated by a blank line.   **bold**   *italic*   [link text](https://…)
    [[Button text|{link}]]   (a button, on a line of its own)

and {placeholders}, filled in when the email goes. Values are escaped, and markup in a value does
nothing, so a visitor's "<b>Ann</b>" or "[[x|https://evil]]" is just text. Every email is HTML
(table-based, inline CSS, 600 px wide) with a plain-text version alongside.

The look every email shares: the logo, accent colour and footer (Owner > Business), and the
sender's name and reply-to address (Owner > Email designs). No row in email_templates means the
built-in wording, so upgrades can improve it. Behind StudioHub these aren't used: the hub writes
invitations and resets, and puts a contact form's message in its own layout.
"""

from __future__ import annotations

import dataclasses
import html
import logging
import re
import sqlite3
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any

from . import business, install, mail
from .config import Settings
from .db import now

log = logging.getLogger("pages")

SUBJECT_MAX = 150
BODY_MAX = 5000


@dataclass(frozen=True, slots=True)
class Template:
    key: str
    label: str
    placeholders: tuple[str, ...]
    required: tuple[str, ...]
    subject: str
    body: str
    to: str
    """Who gets it, in words, for the list."""


TEMPLATES: dict[str, Template] = {
    t.key: t
    for t in (
        Template(
            "invite",
            "Invitation to Pages",
            ("name", "email", "website", "link", "expires", "business"),
            ("link",),
            "Your invitation to work on {website}",
            "Hello {name},\n\nYou've been invited to work on **{website}** in Pages, where its pages and"
            " posts are written and published.\n\nChoose a password to get started:\n\n[[Choose my"
            " password|{link}]]\n\nThen sign in with {email} and that password. The link works once,"
            " until {expires}.",
            "Someone an owner has invited",
        ),
        Template(
            "password_reset",
            "Reset your password",
            ("name", "email", "link", "expires", "business"),
            ("link",),
            "Reset your {business} password",
            "Hello {name},\n\nSomeone (probably you) asked to reset the password for {email}. To choose a"
            " new one:\n\n[[Choose a new password|{link}]]\n\nThe link works once, until {expires}. If this"
            " wasn't you, ignore this email: your password stays as it is.",
            "The person who asked",
        ),
        Template(
            "message",
            "A message from your website",
            ("site", "page", "from", "subject", "details", "message", "link", "business"),
            ("message",),
            "[{site}] {subject}",
            "**{from}** sent a message from {site} ({page}):\n\n{details}\n\n{message}\n\n"
            "[[Open Messages|{link}]]\n\nReply to this email to write back to them.",
            "Each site's own address (its Settings > Site email)",
        ),
    )
}

SAMPLE = {
    "name": "Ruby Walsh",
    "email": "ruby@example.com",
    "website": "Acme Bakery",
    "link": "https://pages.example.com/welcome#sample",
    "expires": "29 Dec 2026, 10:30 UTC",
    "site": "Acme Bakery",
    "page": "/contact",
    "from": "Sam Lee",
    "subject": "Birthday cake",
    "details": "Name: Sam Lee\nEmail: sam@example.com",
    "message": "Hello,\nDo you make gluten-free birthday cakes? I'd like one for Saturday.",
}

_PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


# ---------------------------------------------------------------------------
# The look and the stored templates


def look_settings(conn: sqlite3.Connection) -> install.EmailLook:
    return install.email_look(conn)


def template(conn: sqlite3.Connection, key: str) -> dict[str, Any]:
    base = TEMPLATES[key]
    row = conn.execute("SELECT * FROM email_templates WHERE key = ?", (key,)).fetchone()
    return {
        "key": key,
        "label": base.label,
        "to": base.to,
        "placeholders": list(base.placeholders),
        "required": list(base.required),
        "subject": row["subject"] if row else base.subject,
        "body": row["body"] if row else base.body,
        "customised": row is not None,
        "updated_at": row["updated_at"] if row else None,
    }


def problems(key: str, subject: str, body: str) -> list[str]:
    """What's wrong with a template, in words (empty: it's fine)."""
    base = TEMPLATES[key]
    found: list[str] = []
    if not subject.strip():
        found.append("The subject can't be empty.")
    if len(subject) > SUBJECT_MAX:
        found.append(f"The subject can be at most {SUBJECT_MAX} characters.")
    if "\n" in subject:
        found.append("The subject must be one line.")
    if not body.strip():
        found.append("The body can't be empty.")
    if len(body) > BODY_MAX:
        found.append(f"The body can be at most {BODY_MAX:,} characters.")
    used = set(_PLACEHOLDER.findall(subject + "\n" + body))
    unknown = sorted(used - set(base.placeholders))
    if unknown:
        valid = ", ".join("{" + p + "}" for p in base.placeholders)
        found.append(f"Unknown: {', '.join('{' + u + '}' for u in unknown)}. This email can use {valid}.")
    missing = [p for p in base.required if p not in used]
    if missing:
        found.append(f"It must include {', '.join('{' + p + '}' for p in missing)}.")
    if re.search(r"<[a-zA-Z/!]", body):
        found.append("HTML isn't allowed in the body: use **bold**, *italic*, [text](link) and [[Button|link]].")
    return found


def save_template(conn: sqlite3.Connection, key: str, subject: str, body: str) -> None:
    conn.execute(
        "INSERT INTO email_templates (key, subject, body, updated_at) VALUES (?, ?, ?, ?)"
        " ON CONFLICT (key) DO UPDATE SET subject = excluded.subject, body = excluded.body,"
        " updated_at = excluded.updated_at",
        (key, subject, body, now()),
    )


def reset_template(conn: sqlite3.Connection, key: str) -> None:
    conn.execute("DELETE FROM email_templates WHERE key = ?", (key,))


# ---------------------------------------------------------------------------
# Rendering


def _marked(text: str, values: dict[str, str]) -> tuple[str, list[str]]:
    """Placeholders swapped for markers that markup can't touch; the values, in order."""
    found: list[str] = []

    def swap(match: re.Match[str]) -> str:
        found.append(values.get(match.group(1), ""))
        return f"\x00{len(found) - 1}\x00"

    return _PLACEHOLDER.sub(swap, text), found


def _unmark(text: str, found: list[str], escape: bool) -> str:
    return re.sub(
        "\x00(\\d+)\x00",
        lambda m: html.escape(found[int(m.group(1))]).replace("\n", "<br>") if escape else found[int(m.group(1))],
        text,
    )


def _safe_url(url: str) -> str | None:
    url = url.strip()
    return url if re.match(r"https?://", url) or url.startswith("mailto:") else None


def _inline_html(text: str, found: list[str], link_colour: str) -> str:
    """One paragraph's text: escaped, then **bold**, *italic* and [text](url)."""
    out = html.escape(text, quote=False)

    def link(m: re.Match[str]) -> str:
        url = _safe_url(_unmark(html.unescape(m.group(2)), found, False))
        label = m.group(1)
        if url is None:
            return label
        return f'<a href="{html.escape(url)}" style="color:{link_colour};text-decoration:underline">{label}</a>'

    out = re.sub(r"\[([^\]\n]+)\]\(([^)\s]+)\)", link, out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])", r"<em>\1</em>", out)
    return _unmark(out, found, True)


def _inline_text(text: str, found: list[str]) -> str:
    out = re.sub(r"\[([^\]\n]+)\]\(([^)\s]+)\)", lambda m: f"{m.group(1)} ({m.group(2)})", text)
    out = re.sub(r"\*\*(.+?)\*\*", r"\1", out)
    out = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])", r"\1", out)
    return _unmark(out, found, False)


_BUTTON = re.compile(r"^\[\[([^|\]]+)\|([^\]]+)\]\]$")


@dataclass(frozen=True, slots=True)
class Picture:
    """A picture carried in the email itself, shown where the HTML says cid:<cid>."""

    cid: str
    data: bytes
    mime: str


@dataclass(frozen=True, slots=True)
class Rendered:
    subject: str
    text: str
    html: str
    pictures: tuple[Picture, ...] = ()


@dataclass(frozen=True, slots=True)
class Brand:
    name: str
    accent: str
    logo: str
    """For light backgrounds: the usual one."""
    footer: tuple[str, ...]
    site_url: str
    logo_dark: str = ""
    """For dark backgrounds: shown when the reader's mail app is dark."""


PALETTES = {
    "light": {"page": "#f4f4f7", "card": "#ffffff", "ink": "#1f2330", "muted": "#6b7080", "line": "#e5e6eb"},
    "dark": {"page": "#111318", "card": "#1c1f26", "ink": "#e8e9ee", "muted": "#9aa0ad", "line": "#2c303a"},
}
BAND = {"light": "#ffffff", "dark": "#1f2330"}
"""Behind a logo made for the other kind of background, when there's no logo for this one."""


def brand(conn: sqlite3.Connection, settings: Settings, called: str = "") -> Brand:
    """`called`: what to say when the business has no name yet (the website's own, say)."""
    found = install.business(conn)
    return Brand(
        name=look_settings(conn).sender_name or found.name or called or "Pages",
        accent=found.accent or business.DEFAULT_ACCENT,
        logo=business.logo_url(conn, settings, "light"),
        footer=business.footer(conn),
        site_url=settings.base_url,
        logo_dark=business.logo_url(conn, settings, "dark"),
    )


def _header(b: Brand, scheme: str) -> str:
    """The top of the email for a light or a dark background: that background's logo, else the
    other one on a band of its own colour, else the name."""
    own, other = (b.logo, b.logo_dark) if scheme == "light" else (b.logo_dark, b.logo)
    ink = PALETTES[scheme]["ink"]
    if own:
        return f'<img src="{html.escape(own)}" alt="{html.escape(b.name)}" style="display:block;max-height:48px;max-width:240px;border:0">'
    if other:
        back = BAND["dark" if scheme == "light" else "light"]
        return (
            f'<div style="display:inline-block;padding:10px 14px;border-radius:8px;background:{back}">'
            f'<img src="{html.escape(other)}" alt="{html.escape(b.name)}" style="display:block;max-height:44px;max-width:220px;border:0"></div>'
        )
    return f'<span style="font-size:18px;font-weight:700;color:{ink}">{html.escape(b.name)}</span>'


def render_parts(
    subject: str, body: str, values: dict[str, str], b: Brand, dark: bool = False, *, both: bool = False
) -> Rendered:
    """The email. `dark`: drawn for a dark background (the dark preview). `both`: for sending,
    light as written, and dark where the reader's mail app is dark (prefers-color-scheme), each
    with its own logo. Mail apps that don't follow it (Gmail) show the light one."""
    scheme = "dark" if dark else "light"
    colours = PALETTES[scheme]
    accent = b.accent
    light_accent = business.ink(accent) != "#ffffff"
    link_colour = (colours["ink"] if not dark else accent) if light_accent else accent
    marked, found = _marked(body.replace("\r\n", "\n"), values)
    blocks = [x.strip() for x in re.split(r"\n\s*\n", marked) if x.strip()]
    html_blocks: list[str] = []
    text_blocks: list[str] = []
    for block in blocks:
        button = _BUTTON.match(block)
        if button:
            label_html = _inline_html(button.group(1), found, link_colour)
            url = _safe_url(_unmark(button.group(2), found, False))
            label_text = _inline_text(button.group(1), found)
            if url is None:
                html_blocks.append(f'<p style="margin:0 0 16px">{label_html}</p>')
                text_blocks.append(label_text)
                continue
            html_blocks.append(
                '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:8px 0 20px"><tr>'
                f'<td style="border-radius:8px;background:{accent}">'
                f'<a href="{html.escape(url)}" style="display:inline-block;padding:12px 22px;'
                f'color:{business.ink(accent)};font-weight:600;text-decoration:none;border-radius:8px">'
                f"{label_html}</a></td></tr></table>"
            )
            text_blocks.append(f"{label_text}: {url}")
            continue
        lines = block.split("\n")
        joined = "<br>".join(_inline_html(line, found, link_colour) for line in lines)
        html_blocks.append(f'<p class="sa-text" style="margin:0 0 16px">{joined}</p>')
        text_blocks.append("\n".join(_inline_text(line, found) for line in lines))

    subject_marked, subject_found = _marked(subject, values)
    filled_subject = " ".join(_unmark(subject_marked, subject_found, False).split())
    header = _header(b, scheme)
    style = ""
    if both:
        d = PALETTES["dark"]
        header = (
            f'<div class="sa-light">{header}</div>'
            f'<div class="sa-dark" style="display:none;max-height:0;overflow:hidden;mso-hide:all">{_header(b, "dark")}</div>'
        )
        style = (
            "<style>:root{color-scheme:light dark;supported-color-schemes:light dark}"
            "@media (prefers-color-scheme: dark){"
            f".sa-page{{background:{d['page']}!important}}"
            f".sa-card{{background:{d['card']}!important;border-color:{accent} {d['line']} {d['line']}!important}}"
            f".sa-body,.sa-text,.sa-text strong{{color:{d['ink']}!important}}"
            f".sa-text a{{color:{accent}!important}}"
            f".sa-foot,.sa-foot a{{color:{d['muted']}!important;border-color:{d['line']}!important}}"
            ".sa-light{display:none!important}"
            ".sa-dark{display:block!important;max-height:none!important;overflow:visible!important}"
            "}</style>"
        )
    footer_html = "<br>".join(_inline_html(line, [], colours["muted"]) for line in b.footer)
    footer_html += ("<br>" if footer_html else "") + (
        f'<a href="{html.escape(b.site_url)}" style="color:{colours["muted"]}">{html.escape(b.site_url)}</a>'
    )
    font = "-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
    schemes = "light dark" if both else scheme
    document = (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        f'<meta name="color-scheme" content="{schemes}"><meta name="supported-color-schemes" content="{schemes}">'
        f"<title>{html.escape(filled_subject)}</title>{style}</head>"
        f'<body class="sa-page" style="margin:0;padding:0;background:{colours["page"]}">'
        f'<table role="presentation" class="sa-page" width="100%" cellpadding="0" cellspacing="0" style="background:{colours["page"]}">'
        '<tr><td align="center" style="padding:24px 12px">'
        '<table role="presentation" class="sa-card" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;'
        f'background:{colours["card"]};border:1px solid {colours["line"]};border-top:4px solid {accent};border-radius:12px">'
        f'<tr><td style="padding:24px 28px 8px;font-family:{font}">{header}</td></tr>'
        f'<tr><td class="sa-body" style="padding:12px 28px 8px;font:16px/1.55 {font};color:{colours["ink"]}">'
        f"{''.join(html_blocks)}</td></tr>"
        f'<tr><td class="sa-foot" style="padding:16px 28px 24px;border-top:1px solid {colours["line"]};font:13px/1.5 {font};'
        f'color:{colours["muted"]}">{footer_html}</td></tr>'
        "</table></td></tr></table></body></html>"
    )
    text = "\n\n".join(text_blocks)
    footer_plain = "\n".join(_inline_text(line, []) for line in b.footer)
    text += "\n\n--\n" + (footer_plain + "\n" if footer_plain else "") + b.site_url + "\n"
    return Rendered(filled_subject, text, document)


def render(
    conn: sqlite3.Connection,
    settings: Settings,
    key: str,
    values: dict[str, str],
    *,
    dark: bool = False,
    subject: str | None = None,
    body: str | None = None,
    carry_logo: bool = False,
    called: str = "",
) -> Rendered:
    """`key`'s email with these values (or with a subject and body being tried out).

    `carry_logo`, for an email that goes out: light and dark in one email, and the logos inside
    it (cid:), so they show straight away: most mail apps hold back
    pictures fetched from elsewhere until asked. A logo that can't be carried is left out (the
    business's name shows instead), never linked."""
    found = template(conn, key)
    b = brand(conn, settings, called)
    filled = {"business": b.name, **values}
    pictures: list[Picture] = []
    if carry_logo:
        carried: dict[str, str] = {}
        for field_name in ("logo", "logo_dark"):
            picture = _logo_picture(conn, "dark" if field_name == "logo_dark" else "light")
            if picture:
                pictures.append(picture)
                carried[field_name] = f"cid:{picture.cid}"
            else:
                carried[field_name] = ""
        b = dataclasses.replace(b, logo=carried["logo"], logo_dark=carried["logo_dark"])
    rendered = render_parts(
        subject if subject is not None else found["subject"],
        body if body is not None else found["body"],
        filled,
        b,
        dark,
        both=carry_logo,
    )
    return dataclasses.replace(rendered, pictures=tuple(pictures))


def _logo_picture(conn: sqlite3.Connection, kind: business.Kind) -> Picture | None:
    name = business.logo_name(conn, kind)
    row = business.logo_file(conn, name) if name else None
    return Picture(f"{name}@pages", bytes(row["data"]), str(row["type"])) if row else None


def fill(message: EmailMessage, rendered: Rendered) -> None:
    """Put a rendered email's words, look and pictures into a message to send."""
    message.set_content(rendered.text)
    message.add_alternative(rendered.html, subtype="html")
    page: Any = message.get_body(preferencelist=("html",))
    for picture in rendered.pictures:
        main, _, sub = picture.mime.partition("/")
        page.add_related(picture.data, maintype=main, subtype=sub, cid=f"<{picture.cid}>", disposition="inline")


def send(
    settings: Settings,
    conn: sqlite3.Connection,
    key: str,
    to: str,
    values: dict[str, str],
    *,
    subject: str | None = None,
    body: str | None = None,
) -> bool:
    """Email `key`'s email through the install's sending (Owner > Email). False when it isn't set up
    or didn't take it (logged)."""
    try:
        deliver(settings, conn, key, to, values, subject=subject, body=body)
    except mail.MailError as exc:
        log.warning("Couldn't send %r to %s: %s", key, to, exc)
        return False
    return True


def deliver(
    settings: Settings,
    conn: sqlite3.Connection,
    key: str,
    to: str,
    values: dict[str, str],
    *,
    subject: str | None = None,
    body: str | None = None,
) -> None:
    """As `send`, but says what went wrong (mail.MailError)."""
    server = install.sending(conn)
    if not server.configured:
        raise mail.MailError("Sending isn't set up yet (Owner → Email).")
    rendered = render(conn, settings, key, values, subject=subject, body=body, carry_logo=True)
    message = mail.new_message(
        to=to, sender=server.sender, name=brand(conn, settings).name, subject=rendered.subject,
        reply_to=look_settings(conn).reply_to,
    )  # fmt: skip
    fill(message, rendered)
    mail.transmit(server, settings.data_dir, message)
