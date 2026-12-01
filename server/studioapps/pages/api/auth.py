"""Setting up the first owner, signing in and out, and who you are."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import auth
from ..config import Settings
from ..db import connect, transaction
from .deps import settings

router = APIRouter(prefix="/auth", tags=["auth"])
Cfg = Annotated[Settings, Depends(settings)]


class SetupBody(BaseModel):
    email: str = Field(max_length=254)
    name: str = Field(default="", max_length=120)
    password: str = Field(max_length=1024)


class LoginBody(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=1024)


def _set_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        auth.COOKIE,
        token,
        max_age=auth.SESSION_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
        path="/",
    )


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


@router.post("/login")
def login(body: LoginBody, request: Request, response: Response, cfg: Cfg) -> dict[str, Any]:
    throttle: auth.LoginThrottle = request.app.state.login_throttle
    email_key = "email:" + body.email.strip().casefold()
    client_key = "ip:" + (request.client.host if request.client else "?")
    if throttle.blocked(email_key, client_key):
        raise HTTPException(429, "Too many attempts. Wait 15 minutes and try again.")
    conn = connect(cfg.main_database)
    try:
        user_id = auth.find_login(conn, body.email, body.password)
        if user_id is None:
            throttle.failed(email_key, client_key)
            raise HTTPException(401, "That email and password don't match.")
        throttle.succeeded(email_key)
        token, csrf = auth.start_session(conn, user_id)
        user = auth.session_user(conn, token)
    finally:
        conn.close()
    assert user is not None
    _set_cookie(request, response, token)
    return {"user": user.public(), "csrf": csrf}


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
