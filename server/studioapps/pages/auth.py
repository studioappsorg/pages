"""Signing in: passwords, sessions, the CSRF check, and the throttle on failed logins.

- Passwords are hashed with scrypt (standard library), each with its own salt.
- A session is a random token in an HttpOnly cookie. The database keeps only its SHA-256, so a
  copy of the database can't be used to sign in. Sessions last 30 days from the last use with "Keep
  me signed in"; without it, until the browser closes or 12 hours without use (0.38).
- Every request that changes something must send the session's CSRF token in `X-CSRF-Token`.
  The web app reads it from `GET /auth/me`.
- The first person to set up an install becomes its owner; after that, setup is closed.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request

from .config import Settings
from .db import connect, now, transaction
from .ids import new_id

COOKIE = "ps_session"
SESSION_DAYS = 30
BRIEF_HOURS = 12
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 10
Role = Literal["owner", "user"]

# scrypt: 16 MiB of memory per hash, which is slow enough for attackers and fine for a login.
_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    b64 = base64.urlsafe_b64encode
    return f"scrypt${_N}${_R}${_P}${b64(salt).decode()}${b64(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        kind, n, r, p, salt, digest = stored.split("$")
        if kind != "scrypt":
            return False
        expected = base64.urlsafe_b64decode(digest)
        actual = hashlib.scrypt(
            password.encode(),
            salt=base64.urlsafe_b64decode(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


# A real hash to check against when the email isn't known, so both cases take the same time.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def check_new_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise HTTPException(422, f"Use at least {MIN_PASSWORD} characters for the password.")
    if len(password) > 1024:
        raise HTTPException(422, "That password is too long.")


def check_email(email: str) -> str:
    email = email.strip()
    if not EMAIL.match(email) or len(email) > 254:
        raise HTTPException(422, "That doesn't look like an email address.")
    return email


@dataclass(frozen=True, slots=True)
class User:
    id: str
    email: str
    name: str
    role: Role
    csrf: str = ""

    @property
    def is_owner(self) -> bool:
        return self.role == "owner"

    def public(self) -> dict[str, str]:
        return {"id": self.id, "email": self.email, "name": self.name, "role": self.role}


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _stamp(moment: datetime) -> str:
    return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _lifetime(remember: bool) -> timedelta:
    return timedelta(days=SESSION_DAYS) if remember else timedelta(hours=BRIEF_HOURS)


def user_count(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])


def create_user(conn: sqlite3.Connection, email: str, name: str, password: str, role: Role) -> str:
    user_id = new_id("usr")
    conn.execute(
        "INSERT INTO users (id, email, name, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, email, name.strip()[:120], hash_password(password), role, now()),
    )
    return user_id


def start_session(conn: sqlite3.Connection, user_id: str, *, remember: bool = True) -> tuple[str, str]:
    """A new session: returns (token for the cookie, CSRF token)."""
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    with transaction(conn):
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now(),))
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, csrf, created_at, expires_at, remember)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (_hash_token(token), user_id, csrf, now(), _stamp(datetime.now(UTC) + _lifetime(remember)), int(remember)),
        )
    return token, csrf


def end_session(conn: sqlite3.Connection, token: str) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))


def end_other_sessions(conn: sqlite3.Connection, user_id: str, keep: str | None) -> None:
    """Sign someone out everywhere but the session with this token (None: everywhere)."""
    conn.execute(
        "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (user_id, _hash_token(keep) if keep else "")
    )


def session_user(conn: sqlite3.Connection, token: str) -> User | None:
    row = conn.execute(
        "SELECT u.id, u.email, u.name, u.role, s.csrf, s.expires_at, s.remember FROM sessions s"
        " JOIN users u ON u.id = s.user_id WHERE s.token_hash = ? AND u.active = 1",
        (_hash_token(token),),
    ).fetchone()
    if row is None or row["expires_at"] < now():
        return None
    # Sliding expiry, refreshed at most once a day (or half-hour) so reads don't write on every request.
    lifetime = _lifetime(bool(row["remember"]))
    moment = datetime.now(UTC)
    if row["expires_at"] < _stamp(
        moment + lifetime - (timedelta(days=1) if row["remember"] else timedelta(minutes=30))
    ):
        with transaction(conn):
            conn.execute(
                "UPDATE sessions SET expires_at = ? WHERE token_hash = ?",
                (_stamp(moment + lifetime), _hash_token(token)),
            )
    return User(row["id"], row["email"], row["name"], row["role"], row["csrf"])


def find_login(conn: sqlite3.Connection, email: str, password: str) -> str | None:
    row = conn.execute(
        "SELECT id, password_hash FROM users WHERE email = ? AND active = 1 AND password_hash != '!'", (email.strip(),)
    ).fetchone()
    if row is None:
        verify_password(password, _DUMMY_HASH)
        return None
    return str(row["id"]) if verify_password(password, row["password_hash"]) else None


class LoginThrottle:
    """At most `limit` failed logins per email address and per client address within `window`.
    In memory: one process serves the whole install."""

    def __init__(self, limit: int = 10, window: timedelta = timedelta(minutes=15)) -> None:
        self.limit = limit
        self.window = window.total_seconds()
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, moment: float) -> list[float]:
        recent = [t for t in self._failures.get(key, []) if moment - t < self.window]
        self._failures[key] = recent
        return recent

    def blocked(self, *keys: str) -> bool:
        moment = time.monotonic()
        with self._lock:
            return any(len(self._recent(k, moment)) >= self.limit for k in keys)

    def failed(self, *keys: str) -> None:
        moment = time.monotonic()
        with self._lock:
            for key in keys:
                self._recent(key, moment).append(moment)

    def succeeded(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


# --------------------------------------------------------------------------- dependencies

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def current_user(request: Request) -> User:
    """The signed-in person, or 401. Requests that change something must carry the CSRF token.
    Behind StudioHub the gateway says who it is (and has checked the token)."""
    settings: Settings = getattr(request.state, "settings", None) or request.app.state.settings
    if settings.hub:
        from .hub import header_user

        user: User = header_user(request, settings)
        if request.method not in _SAFE_METHODS:
            sent = request.headers.get("x-csrf-token", "")
            if not (user.csrf and hmac.compare_digest(sent.encode(), user.csrf.encode())):
                raise HTTPException(403, "This request is missing its security token. Reload the page.")
        return user
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Sign in first.")
    conn = connect(settings.main_database)
    try:
        found = session_user(conn, token)
    finally:
        conn.close()
    if found is None:
        raise HTTPException(401, "Your session has ended. Sign in again.")
    user = found
    if request.method not in _SAFE_METHODS:
        sent = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(sent.encode(), user.csrf.encode()):
            raise HTTPException(403, "This request is missing its security token. Reload the page.")
    return user


def owner(user: Annotated[User, Depends(current_user)]) -> User:
    if not user.is_owner:
        raise HTTPException(403, "Only the site's owners can do that.")
    return user


SignedIn = Annotated[User, Depends(current_user)]
Owner = Annotated[User, Depends(owner)]
