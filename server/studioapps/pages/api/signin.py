"""Signing in on its own, without StudioHub (0.38, signin.py): the second step after the password, or
a passkey alone; links by email (an invitation, a forgotten password); and My settings → Sign-in.
Behind StudioHub these answer 409: the hub signs people in."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import auth, install, signin, sites
from ..auth import SignedIn
from ..config import Settings
from ..connections import _decrypt, _encrypt
from ..db import transaction
from .auth import after_password, alone, signed_in
from .deps import settings

router = APIRouter(tags=["auth"], dependencies=[Depends(alone)])
Cfg = Annotated[Settings, Depends(settings)]
Token = Annotated[str, Field(min_length=10, max_length=100)]
SECOND = ("second", "second-brief")
"""A sign-in waiting for its second step; "-brief" without Keep me signed in."""


class MaybeStep(BaseModel):
    token: Token | None = None
    remember: bool = True
    """For a passkey alone (no token): Keep me signed in."""


class CodeAnswer(BaseModel):
    token: Token
    code: str = Field(min_length=1, max_length=40)


class PasskeyAnswer(BaseModel):
    token: Token
    answer: dict[str, Any]
    name: str = Field(default="", max_length=60)


class Forgot(BaseModel):
    email: str = Field(max_length=254)


class LinkOpen(BaseModel):
    purpose: Literal["invite", "reset"]
    token: Token


class LinkUse(LinkOpen):
    password: str = Field(max_length=1024)


class Rename(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@contextmanager
def _said() -> Iterator[None]:
    """A step that can't go on is a 422 that says why."""
    try:
        yield
    except signin.SignInProblem as exc:
        raise HTTPException(422, str(exc)) from exc


def _remember(step: Any) -> bool:
    return not str(step["purpose"]).endswith("-brief")


def _throttle(request: Request, key: str) -> None:
    throttle: auth.LoginThrottle = request.app.state.login_throttle
    keys = (key, "links:" + (request.client.host if request.client else "?"))
    if throttle.blocked(*keys):
        raise HTTPException(429, "Too many attempts. Wait 15 minutes and try again.")
    throttle.failed(*keys)  # every ask counts: links aren't something to try many of


# --------------------------------------------------------------------------- the second step


@router.post("/auth/login/code")
def login_code(body: CodeAnswer, request: Request, response: Response, cfg: Cfg) -> dict[str, Any]:
    with sites.main_db(cfg) as conn, transaction(conn), _said():
        step = signin.load_step(conn, body.token, *SECOND)
        used = signin.check_code(cfg, conn, step["user_id"], body.code)
        if used is None:
            signin.failed(conn, step)  # kept: the attempt counts even though the code was wrong
        else:
            signin.finish_step(conn, step)
    if used is None:
        raise HTTPException(422, "That code isn't right. Try the newest one in your app.")
    return signed_in(cfg, request, response, step["user_id"], remember=_remember(step))


@router.post("/auth/login/passkey/options")
def login_passkey_options(body: MaybeStep, cfg: Cfg) -> dict[str, Any]:
    """With the token from the password step, only that person's passkeys; without, any passkey
    here (signing in with a passkey alone)."""
    with sites.main_db(cfg) as conn, transaction(conn), _said():
        if body.token:
            step = signin.load_step(conn, body.token, *SECOND)
            options = signin.sign_in_options(cfg, conn, step["user_id"])
            signin.set_challenge(conn, step, options.challenge)
            return {"options": options.json, "token": body.token}
        options = signin.sign_in_options(cfg, conn, None)
        purpose = "passkey" if body.remember else "passkey-brief"
        return {"options": options.json, "token": signin.start_step(conn, None, purpose, options.challenge)}


@router.post("/auth/login/passkey")
def login_passkey(body: PasskeyAnswer, request: Request, response: Response, cfg: Cfg) -> dict[str, Any]:
    with sites.main_db(cfg) as conn, transaction(conn), _said():
        step = signin.load_step(conn, body.token, *SECOND, "passkey", "passkey-brief")
        if not step["challenge"]:
            raise signin.SignInProblem("Ask for the passkey first.")
        user_id = signin.check_passkey(cfg, conn, step["challenge"], body.answer, step["user_id"])
        signin.finish_step(conn, step)
    return signed_in(cfg, request, response, user_id, remember=_remember(step))


# --------------------------------------------------------------------------- links by email


@router.post("/auth/forgot", status_code=204)
def forgot(body: Forgot, request: Request, cfg: Cfg, later: BackgroundTasks) -> None:
    """Email a link to choose a new password. Answers the same whether or not there's such a person."""
    email = auth.check_email(body.email)
    _throttle(request, f"forgot:{email.casefold()}")
    later.add_task(signin.request_reset, cfg, email)


@router.post("/auth/link")
def open_link(body: LinkOpen, cfg: Cfg) -> dict[str, Any]:
    """Who a link is for, to show before they choose a password."""
    with sites.main_db(cfg) as conn, _said():
        row = signin.open_link(conn, body.token, body.purpose)
        return {"name": row["name"], "email": row["email"], "website": signin.website_for(conn, row["id"])}


@router.post("/auth/link/password")
def use_link(body: LinkUse, request: Request, response: Response, cfg: Cfg) -> dict[str, Any]:
    """Choose a password from a link, and sign in."""
    with sites.main_db(cfg) as conn, transaction(conn), _said():
        user_id = signin.use_link(conn, body.token, body.purpose, body.password)
        if body.purpose == "invite":
            row = conn.execute("SELECT name, email FROM users WHERE id = ?", (user_id,)).fetchone()
            install.event(conn, "people.joined", f"{row['name'] or row['email']} accepted their invitation")
    return after_password(cfg, request, response, user_id)


# --------------------------------------------------------------------------- My settings → Sign-in


@router.get("/me/security")
def security(cfg: Cfg, me: SignedIn) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        return signin.status(conn, signin._user(conn, me.id))


@router.post("/me/security/authenticator")
def authenticator_offer(cfg: Cfg, me: SignedIn) -> dict[str, Any]:
    """Start adding an authenticator app: its QR code. The secret waits, encrypted, beside a token
    until the first code from the app proves it's set up."""
    with sites.main_db(cfg) as conn, transaction(conn):
        offer = signin.authenticator_offer(conn, signin._user(conn, me.id))
        token = signin.start_step(conn, me.id, "authenticator", _encrypt(cfg.data_dir, offer["secret"]))
    return {**offer, "token": token}


@router.post("/me/security/authenticator/confirm")
def authenticator_confirm(body: CodeAnswer, cfg: Cfg, me: SignedIn) -> dict[str, Any]:
    with sites.main_db(cfg) as conn, _said():
        wrong = None
        with transaction(conn):
            step = signin.load_step(conn, body.token, "authenticator")
            if step["user_id"] != me.id:
                raise signin.SignInProblem("Start adding the app again.")
            try:
                codes = signin.add_authenticator(cfg, conn, me.id, _decrypt(cfg.data_dir, step["challenge"]), body.code)
                signin.finish_step(conn, step)
            except signin.SignInProblem as exc:
                signin.failed(conn, step)
                wrong = exc
        if wrong:
            raise wrong
        return {"status": signin.status(conn, signin._user(conn, me.id)), "recovery_codes": codes}


@router.post("/me/security/passkeys/options")
def passkey_options(cfg: Cfg, me: SignedIn) -> dict[str, Any]:
    with sites.main_db(cfg) as conn, transaction(conn):
        options = signin.passkey_options(cfg, conn, signin._user(conn, me.id))
        return {"options": options.json, "token": signin.start_step(conn, me.id, "add-passkey", options.challenge)}


@router.post("/me/security/passkeys")
def passkey_add(body: PasskeyAnswer, cfg: Cfg, me: SignedIn) -> dict[str, Any]:
    with sites.main_db(cfg) as conn, _said():
        with transaction(conn):
            step = signin.load_step(conn, body.token, "add-passkey")
            if step["user_id"] != me.id:
                raise signin.SignInProblem("Start adding the passkey again.")
            codes = signin.add_passkey(cfg, conn, me.id, step["challenge"], body.answer, body.name)
            signin.finish_step(conn, step)
        return {"status": signin.status(conn, signin._user(conn, me.id)), "recovery_codes": codes}


@router.patch("/me/security/factors/{factor_id}")
def rename_factor(factor_id: str, body: Rename, cfg: Cfg, me: SignedIn) -> dict[str, Any]:
    with sites.main_db(cfg) as conn, _said():
        with transaction(conn):
            signin.rename_passkey(conn, me.id, factor_id, body.name)
        return signin.status(conn, signin._user(conn, me.id))


@router.delete("/me/security/factors/{factor_id}")
def remove_factor(factor_id: str, cfg: Cfg, me: SignedIn) -> dict[str, Any]:
    with sites.main_db(cfg) as conn, _said():
        with transaction(conn):
            signin.remove_factor(conn, me.id, factor_id)
        return signin.status(conn, signin._user(conn, me.id))


@router.post("/me/security/recovery-codes")
def recovery_codes(cfg: Cfg, me: SignedIn) -> dict[str, Any]:
    """Ten new recovery codes; the old ones stop working."""
    with sites.main_db(cfg) as conn:
        if not signin.has_factor(conn, me.id):
            raise HTTPException(409, "Turn on two-step sign-in first.")
        with transaction(conn):
            codes = signin.new_recovery_codes(conn, me.id)
        return {"status": signin.status(conn, signin._user(conn, me.id)), "recovery_codes": codes}
