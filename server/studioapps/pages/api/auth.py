"""Setting up the first owner, signing in and out, and who you are.

Signing in takes two steps, as a measure against bots (0.38): the email, then the password. The
server only takes the password with the first step's token, and not sooner than a person could type
it. Someone with two-step sign-in then has a code or passkey to give (api/signin.py)."""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import auth, business, signin
from ..config import Settings
from ..db import connect, transaction
from .deps import settings

router = APIRouter(prefix="/auth", tags=["auth"])
Cfg = Annotated[Settings, Depends(settings)]

STEP_MIN_SECONDS = 1.0
STEP_MAX_SECONDS = 15 * 60


def alone(cfg: Cfg) -> None:
    """For routes only Pages on its own has: behind StudioHub, these are the hub's."""
    if cfg.hub:
        raise HTTPException(409, "This is looked after in StudioHub.")


class SetupBody(BaseModel):
    email: str = Field(max_length=254)
    name: str = Field(default="", max_length=120)
    password: str = Field(max_length=1024)


class LoginStart(BaseModel):
    email: str = Field(min_length=1, max_length=254)


class LoginBody(LoginStart):
    password: str = Field(max_length=1024)
    token: str = Field(min_length=10, max_length=200)
    """From /auth/login/start, for the same email."""
    remember: bool = True
    """Keep me signed in: 30 days. Off: until the browser closes, or 12 hours without use."""


class PasswordChange(BaseModel):
    current: str = Field(max_length=1024)
    new: str = Field(max_length=1024)


def _set_cookie(request: Request, response: Response, token: str, remember: bool = True) -> None:
    response.set_cookie(
        auth.COOKIE,
        token,
        # Without "Keep me signed in", no expiry: the browser forgets it when it closes.
        max_age=auth.SESSION_DAYS * 86400 if remember else None,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )


def signed_in(
    cfg: Settings, request: Request, response: Response, user_id: str, *, remember: bool = True
) -> dict[str, Any]:
    """Start a session for someone who's finished signing in."""
    conn = connect(cfg.main_database)
    try:
        token, csrf = auth.start_session(conn, user_id, remember=remember)
        user = auth.session_user(conn, token)
    finally:
        conn.close()
    if user is None:
        raise HTTPException(401, "You can't sign in here any more. Ask an owner.")
    _set_cookie(request, response, token, remember)
    return {"user": user.public(), "csrf": csrf}


def after_password(
    cfg: Settings, request: Request, response: Response, user_id: str, *, remember: bool = True
) -> dict[str, Any]:
    """The password was right: signed in, or, for someone with two-step sign-in, a token for the
    second step (`two_step`), and no session until it's done."""
    conn = connect(cfg.main_database)
    try:
        if signin.has_factor(conn, user_id):
            with transaction(conn):
                token = signin.start_step(conn, user_id, "second" if remember else "second-brief")
            return {"two_step": {"token": token, "methods": signin.methods(conn, user_id)}}
    finally:
        conn.close()
    return signed_in(cfg, request, response, user_id, remember=remember)


@router.get("/status")
def status(cfg: Cfg) -> dict[str, bool]:
    """Whether the install still needs its first owner (the web app shows Setup instead of Login)."""
    if cfg.hub:
        return {"needs_setup": False}
    conn = connect(cfg.main_database)
    try:
        return {"needs_setup": auth.user_count(conn) == 0}
    finally:
        conn.close()


@router.post("/setup")
def setup(body: SetupBody, request: Request, response: Response, cfg: Cfg) -> dict[str, Any]:
    email = auth.check_email(body.email)
    auth.check_new_password(body.password)
    conn = connect(cfg.main_database)
    try:
        with transaction(conn):
            if auth.user_count(conn) > 0:
                raise HTTPException(409, "This install is already set up. Sign in instead.")
            user_id = auth.create_user(conn, email, body.name, body.password, "owner")
        token, csrf = auth.start_session(conn, user_id)
    finally:
        conn.close()
    _set_cookie(request, response, token)
    return {"user": {"id": user_id, "email": email, "name": body.name.strip(), "role": "owner"}, "csrf": csrf}


def _step_token(request: Request, email: str, issued: float) -> str:
    key: bytes = request.app.state.login_key
    return f"{issued:.3f}~" + hmac.new(key, f"{issued:.3f}|{email}".encode(), hashlib.sha256).hexdigest()


def _step_ok(request: Request, email: str, token: str) -> bool:
    try:
        issued = float(token.partition("~")[0])
    except ValueError:
        return False
    in_time = STEP_MIN_SECONDS <= time.time() - issued <= STEP_MAX_SECONDS
    return in_time and hmac.compare_digest(_step_token(request, email, issued).encode(), token.encode())


@router.get("/look", dependencies=[Depends(alone)])
def look(cfg: Cfg) -> dict[str, Any]:
    """The sign-in page's look (Owner → Business). Public: shown before anyone signs in."""
    conn = connect(cfg.main_database)
    try:
        return business.for_sign_in(conn, cfg)
    finally:
        conn.close()


@router.post("/login/start", dependencies=[Depends(alone)])
def login_start(body: LoginStart, request: Request) -> dict[str, str]:
    """Says nothing about whether there's such a person: every email gets a token."""
    return {"token": _step_token(request, body.email.strip().casefold(), time.time())}


@router.post("/login", dependencies=[Depends(alone)])
def login(body: LoginBody, request: Request, response: Response, cfg: Cfg) -> dict[str, Any]:
    throttle: auth.LoginThrottle = request.app.state.login_throttle
    email = body.email.strip().casefold()
    email_key = "email:" + email
    client_key = "ip:" + (request.client.host if request.client else "?")
    if throttle.blocked(email_key, client_key):
        raise HTTPException(429, "Too many attempts. Wait 15 minutes and try again.")
    if not _step_ok(request, email, body.token):
        throttle.failed(email_key, client_key)
        raise HTTPException(422, "That sign-in took too long or skipped a step. Enter your email again.")
    conn = connect(cfg.main_database)
    try:
        user_id = auth.find_login(conn, body.email, body.password)
    finally:
        conn.close()
    if user_id is None:
        throttle.failed(email_key, client_key)
        raise HTTPException(401, "That email and password don't match.")
    throttle.succeeded(email_key)
    return after_password(cfg, request, response, user_id, remember=body.remember)


@router.post("/password", status_code=204, dependencies=[Depends(alone)])
def change_password(body: PasswordChange, request: Request, cfg: Cfg, user: auth.SignedIn) -> None:
    """Also signs you out everywhere else."""
    throttle: auth.LoginThrottle = request.app.state.login_throttle
    if throttle.blocked(f"password:{user.id}"):
        raise HTTPException(429, "Too many attempts. Wait 15 minutes and try again.")
    conn = connect(cfg.main_database)
    try:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user.id,)).fetchone()
        if not auth.verify_password(body.current, row["password_hash"]):
            throttle.failed(f"password:{user.id}")
            raise HTTPException(422, "Your current password isn't right.")
        auth.check_new_password(body.new)
        with transaction(conn):
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (auth.hash_password(body.new), user.id))
            auth.end_other_sessions(conn, user.id, request.cookies.get(auth.COOKIE))
    finally:
        conn.close()


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, cfg: Cfg, _: auth.SignedIn) -> None:
    token = request.cookies.get(auth.COOKIE, "")
    conn = connect(cfg.main_database)
    try:
        auth.end_session(conn, token)
    finally:
        conn.close()
    response.delete_cookie(auth.COOKIE, path="/")


@router.get("/me")
def me(user: auth.SignedIn) -> dict[str, Any]:
    return {"user": user.public(), "csrf": user.csrf}
