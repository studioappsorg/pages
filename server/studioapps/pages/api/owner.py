"""The Owner area (0.38), for Pages on its own: the business and its logos, the mail server, the
emails' wording, and what's happened. Behind StudioHub these answer 409: the hub has its own."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import business, email_design, install, mail, sites
from ..auth import Owner, check_email
from ..config import Settings
from ..connections import _encrypt
from ..db import transaction
from .auth import alone
from .deps import settings

router = APIRouter(prefix="/install", tags=["owner"], dependencies=[Depends(alone)])
logos = APIRouter(include_in_schema=False)
Cfg = Annotated[Settings, Depends(settings)]


@logos.get("/p/logo/{name}")
def logo(name: str, cfg: Cfg) -> Response:
    """A logo, for the sign-in page: public, and kept by browsers, as a new one has a new name."""
    if cfg.hub or not business.LOGO_NAME.match(name):
        raise HTTPException(404)
    with sites.main_db(cfg) as conn:
        found = business.logo_file(conn, name)
    if found is None:
        raise HTTPException(404)
    return Response(
        bytes(found["data"]),
        media_type=found["type"],
        headers={"Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"},
    )


# --------------------------------------------------------------------------- the business


@router.get("/business")
def get_business(cfg: Cfg, _: Owner) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        return business.current(conn, cfg)


@router.put("/business")
def put_business(body: install.Business, cfg: Cfg, _: Owner) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        with transaction(conn):
            install.write(conn, "business", body)
            install.event(conn, "business", "Changed the business's details")
        return business.current(conn, cfg)


@router.post("/business/logo")
async def put_logo(cfg: Cfg, _: Owner, file: UploadFile, kind: business.Kind = "light") -> dict[str, Any]:
    data = await file.read(business.LOGO_MAX + 1)
    with sites.main_db(cfg) as conn:
        try:
            with transaction(conn):
                business.set_logo(conn, data, kind)
                install.event(conn, "business", "Changed the logo")
        except business.LogoProblem as exc:
            raise HTTPException(422, str(exc)) from exc
        return business.current(conn, cfg)


@router.delete("/business/logo")
def delete_logo(cfg: Cfg, _: Owner, kind: business.Kind = "light") -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        with transaction(conn):
            business.remove_logo(conn, kind)
            install.event(conn, "business", "Took the logo away")
        return business.current(conn, cfg)


# --------------------------------------------------------------------------- the mail server


def _sending(value: install.Sending) -> dict[str, Any]:
    return {
        **value.model_dump(exclude={"password"}),
        "password_set": bool(value.password),
        "configured": value.configured,
    }


@router.get("/sending")
def get_sending(cfg: Cfg, _: Owner) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        return _sending(install.sending(conn))


@router.put("/sending")
def put_sending(body: install.Sending, cfg: Cfg, _: Owner) -> dict[str, Any]:
    """An empty password keeps the one already kept (for the same server); an empty server turns
    sending off."""
    if body.host and not body.sender:
        raise HTTPException(422, "Fill in the address emails are sent from.")
    with sites.main_db(cfg) as conn:
        kept = install.sending(conn)
        if not body.host:
            value = install.Sending()
        elif body.password:
            value = body.model_copy(update={"password": _encrypt(cfg.data_dir, body.password)})
        else:
            if kept.password and body.username and body.host != kept.host:
                raise HTTPException(422, "Enter the password for the new mail server.")
            value = body.model_copy(update={"password": kept.password if body.username else ""})
        with transaction(conn):
            install.write(conn, "sending", value)
            install.event(conn, "sending", f"Email goes out through {value.host}" if value.host else "Turned email off")
        return _sending(value)


class To(BaseModel):
    to: str = Field(max_length=254)


@router.post("/sending/test")
def test_sending(body: To, cfg: Cfg, me: Owner) -> dict[str, Any]:
    to = check_email(body.to)
    with sites.main_db(cfg) as conn:
        try:
            email_design.deliver(
                cfg, conn, "invite", to, {**email_design.SAMPLE, "link": cfg.base_url},
                subject="A test from Pages",
                body="This is a test of your email settings. It arrived, so they work.\n\n[[Open Pages|{link}]]",
            )  # fmt: skip
        except mail.MailError as exc:
            raise HTTPException(422, str(exc)) from exc
    return {"to": to}


# --------------------------------------------------------------------------- the emails


class Draft(BaseModel):
    subject: str = Field(max_length=email_design.SUBJECT_MAX * 2)
    body: str = Field(max_length=email_design.BODY_MAX * 2)


def _known(key: str) -> str:
    if key not in email_design.TEMPLATES:
        raise HTTPException(404, "There's no email by that name.")
    return key


Key = Annotated[str, Depends(_known)]


def _checked(key: str, draft: Draft) -> None:
    found = email_design.problems(key, draft.subject, draft.body)
    if found:
        raise HTTPException(422, " ".join(found))


def _look(cfg: Settings) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        b = email_design.brand(conn, cfg)
        return {
            **install.email_look(conn).model_dump(),
            "business_name": install.business(conn).name,
            "logo": b.logo,
            "accent": b.accent,
        }


@router.get("/emails/look")
def get_look(cfg: Cfg, _: Owner) -> dict[str, Any]:
    return _look(cfg)


@router.put("/emails/look")
def put_look(body: install.EmailLook, cfg: Cfg, _: Owner) -> dict[str, Any]:
    with sites.main_db(cfg) as conn, transaction(conn):
        install.write(conn, "email_look", body)
        install.event(conn, "emails", "Changed who emails are from")
    return _look(cfg)


@router.get("/emails")
def emails(cfg: Cfg, _: Owner) -> list[dict[str, Any]]:
    with sites.main_db(cfg) as conn:
        return [email_design.template(conn, key) for key in email_design.TEMPLATES]


@router.put("/emails/{key}")
def put_email(key: Key, body: Draft, cfg: Cfg, _: Owner) -> dict[str, Any]:
    _checked(key, body)
    with sites.main_db(cfg) as conn:
        with transaction(conn):
            email_design.save_template(conn, key, body.subject.strip(), body.body.strip())
            install.event(conn, "emails", f"Changed the email “{email_design.TEMPLATES[key].label}”")
        return email_design.template(conn, key)


@router.delete("/emails/{key}")
def reset_email(key: Key, cfg: Cfg, _: Owner) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        with transaction(conn):
            email_design.reset_template(conn, key)
            install.event(conn, "emails", f"Put the email “{email_design.TEMPLATES[key].label}” back")
        return email_design.template(conn, key)


@router.post("/emails/{key}/preview")
def preview_email(key: Key, body: Draft, cfg: Cfg, _: Owner) -> dict[str, Any]:
    """How an email looks, with sample values."""
    _checked(key, body)
    with sites.main_db(cfg) as conn:
        light, dark = (
            email_design.render(conn, cfg, key, email_design.SAMPLE, subject=body.subject, body=body.body, dark=dark)
            for dark in (False, True)
        )
    return {"subject": light.subject, "text": light.text, "html": light.html, "html_dark": dark.html}


@router.post("/emails/{key}/test")
def test_email(key: Key, body: Draft, cfg: Cfg, me: Owner) -> dict[str, Any]:
    """Email yourself this email, with sample values."""
    _checked(key, body)
    with sites.main_db(cfg) as conn:
        try:
            email_design.deliver(
                cfg, conn, key, me.email, email_design.SAMPLE, subject=body.subject, body=body.body
            )  # fmt: skip
        except mail.MailError as exc:
            raise HTTPException(422, str(exc)) from exc
    return {"to": me.email}


# --------------------------------------------------------------------------- what's happened


@router.get("/activity")
def activity(
    cfg: Cfg, _: Owner, limit: Annotated[int, Query(ge=1, le=200)] = 50, offset: Annotated[int, Query(ge=0)] = 0
) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        return install.events(conn, limit, offset)
