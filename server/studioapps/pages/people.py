"""The install's people and who works on each site (0.20).

Owners add people to the install (standalone; behind StudioHub people come from the hub) and
give them sites. A site's managers can give its other people their roles too. access.py says
what each role can do.
"""

from __future__ import annotations

import secrets
import sqlite3
from typing import Any

from .access import ROLES
from .auth import Role, check_email, check_new_password, create_user, hash_password
from .db import now, transaction
from .editing import Conflict
from .signin import UNUSABLE_PASSWORD
from .sites import NotFound


def listing(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Everyone who can sign in (or could: `active` false when the hub took their access away)."""
    rows = conn.execute(
        "SELECT id, email, name, role, active, hub_user_id, password_hash,"
        " EXISTS (SELECT 1 FROM mfa_factors WHERE user_id = users.id) AS two_step FROM users ORDER BY role = 'user', name COLLATE NOCASE, email"
    ).fetchall()
    sites = conn.execute(
        "SELECT site_members.user_id, site_members.site_id, site_members.role, sites.name FROM site_members"
        " JOIN sites ON sites.id = site_members.site_id ORDER BY sites.created_at"
    ).fetchall()
    given: dict[str, list[dict[str, str]]] = {}
    for s in sites:
        given.setdefault(s["user_id"], []).append({"site": s["site_id"], "name": s["name"], "role": s["role"]})
    return [
        {"id": r["id"], "email": r["email"], "name": r["name"], "role": r["role"], "active": bool(r["active"]),
         "fromHub": r["hub_user_id"] is not None, "invited": r["password_hash"] == UNUSABLE_PASSWORD,
         "twoStep": bool(r["two_step"]), "sites": given.get(r["id"], [])}
        for r in rows
    ]  # fmt: skip


def add(conn: sqlite3.Connection, email: str, name: str, password: str | None, role: Role) -> dict[str, Any]:
    """Someone new. Without a password they're invited: they choose their own from a link by email."""
    email = check_email(email)
    if password is not None:
        check_new_password(password)
    if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
        raise Conflict(f"{email} can already sign in.")
    user_id = create_user(conn, email, name, password or secrets.token_urlsafe(32), role)
    if password is None:
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (UNUSABLE_PASSWORD, user_id))
    return one(conn, user_id)


def one(conn: sqlite3.Connection, user_id: str) -> dict[str, Any]:
    for person in listing(conn):
        if person["id"] == user_id:
            return person
    raise NotFound(user_id)


def _other_owners(conn: sqlite3.Connection, user_id: str) -> int:
    """Owners besides this person who can sign in (someone still invited can't yet)."""
    return int(
        conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'owner' AND active = 1 AND id != ? AND password_hash != ?",
            (user_id, UNUSABLE_PASSWORD),
        ).fetchone()[0]
    )


def change(conn: sqlite3.Connection, user_id: str, changes: dict[str, Any], *, me: str) -> dict[str, Any]:
    row = conn.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise NotFound(user_id)
    with transaction(conn):
        if "name" in changes:
            conn.execute("UPDATE users SET name = ? WHERE id = ?", (str(changes["name"]).strip()[:120], user_id))
        if "role" in changes and changes["role"] != row["role"]:
            if row["role"] == "owner" and not _other_owners(conn, user_id):
                raise Conflict("There must always be an owner. Make someone else an owner first.")
            conn.execute("UPDATE users SET role = ? WHERE id = ?", (changes["role"], user_id))
            if changes["role"] == "owner":  # owners have every site already
                conn.execute("DELETE FROM site_members WHERE user_id = ?", (user_id,))
        if changes.get("password"):
            check_new_password(str(changes["password"]))
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(changes["password"]), user_id)
            )
            if user_id != me:  # their sessions end; they sign in with the new one
                conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    return next(p for p in listing(conn) if p["id"] == user_id)


def remove(conn: sqlite3.Connection, user_id: str, *, me: str) -> None:
    row = conn.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise NotFound(user_id)
    if user_id == me:
        raise Conflict("You can't remove yourself. Ask another owner.")
    if row["role"] == "owner" and not _other_owners(conn, user_id):
        raise Conflict("There must always be an owner.")
    with transaction(conn):
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


# --------------------------------------------------------------------------- one site


def members(conn: sqlite3.Connection, site_id: str) -> list[dict[str, Any]]:
    """Who works on the site: its owners (every site is theirs), then the people given it."""
    rows = conn.execute(
        "SELECT users.id, users.name, users.email, 'owner' AS role FROM users WHERE role = 'owner' AND active = 1"
        " UNION ALL SELECT users.id, users.name, users.email, site_members.role FROM site_members"
        " JOIN users ON users.id = site_members.user_id WHERE site_members.site_id = ? AND users.active = 1",
        (site_id,),
    ).fetchall()
    order = {"owner": 0, "manager": 1, "editor": 2, "author": 3}
    found = [{"id": r["id"], "name": r["name"], "email": r["email"], "role": r["role"]} for r in rows]
    return sorted(found, key=lambda m: (order[m["role"]], (m["name"] or m["email"]).lower()))


def give(conn: sqlite3.Connection, site_id: str, user_id: str, role: str) -> list[dict[str, Any]]:
    if role not in ROLES:
        raise Conflict(f"A role is one of {', '.join(ROLES)}.")
    row = conn.execute("SELECT role, active FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None or not row["active"]:
        raise NotFound(user_id)
    if row["role"] == "owner":
        raise Conflict("Owners can already do everything on every site.")
    with transaction(conn):
        conn.execute(
            "INSERT INTO site_members (site_id, user_id, role, added_at) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (site_id, user_id) DO UPDATE SET role = excluded.role",
            (site_id, user_id, role, now()),
        )
    return members(conn, site_id)


def take_away(conn: sqlite3.Connection, site_id: str, user_id: str) -> list[dict[str, Any]]:
    with transaction(conn):
        conn.execute("DELETE FROM site_members WHERE site_id = ? AND user_id = ?", (site_id, user_id))
    return members(conn, site_id)
