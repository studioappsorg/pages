"""Messages from Contact form sections, and the mail server that emails them (0.19)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from .. import forms, mail, sites
from ..access import SiteUser, site_access
from ..config import Settings
from .deps import settings

router = APIRouter(tags=["messages"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]


@router.get("/sites/{site_id}/messages")
def list_messages(site_id: str, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return {"messages": forms.listing(conn), "unread": forms.unread(conn), "mail": mail.read(conn)["configured"]}


@router.get("/sites/{site_id}/messages/unread")
def unread(site_id: str, cfg: Cfg) -> dict[str, int]:
    with sites.site_db(cfg, site_id) as conn:
        return {"unread": forms.unread(conn)}


class Read(BaseModel):
    read: bool


@router.patch("/sites/{site_id}/messages/{message_id}")
def mark(site_id: str, message_id: str, body: Read, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        if conn.execute("UPDATE messages SET read = ? WHERE id = ?", (int(body.read), message_id)).rowcount == 0:
            raise HTTPException(404)
        return {"read": body.read, "unread": forms.unread(conn)}


@router.delete("/sites/{site_id}/messages/{message_id}", status_code=204)
def delete(site_id: str, message_id: str, cfg: Cfg) -> Response:
    with sites.site_db(cfg, site_id) as conn:
        if conn.execute("DELETE FROM messages WHERE id = ?", (message_id,)).rowcount == 0:
            raise HTTPException(404)
    return Response(status_code=204)


class Body(BaseModel):
    value: dict[str, Any]


@router.get("/sites/{site_id}/mail")
def get_mail(site_id: str, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return mail.read(conn)


@router.put("/sites/{site_id}/mail")
def put_mail(site_id: str, body: Body, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        try:
            return mail.save(conn, cfg.data_dir, body.value)
        except mail.MailError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.post("/sites/{site_id}/mail/test")
def test_mail(site_id: str, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    """Send a test email to the site's address."""
    with sites.site_db(cfg, site_id) as conn:
        name = str(conn.execute("SELECT name FROM site").fetchone()["name"])
        subject, text = (
            "A test from Pages",
            f"This is a test. Messages from {name}'s contact forms will arrive like this.",
        )
        fields = {"name": "Pages", "subject": subject, "message": text}
        try:
            rendered = None if cfg.hub else forms.designed(cfg, site_id, name, "/", fields)
            mail.send(conn, cfg.data_dir, subject=rendered.subject if rendered else f"[{name}] {subject}", body=text,
                      name=name, rendered=rendered)  # fmt: skip
        except mail.MailError as exc:
            return {"sent": False, "error": str(exc)}
        return {"sent": True, "to": mail.read(conn)["to"]}
