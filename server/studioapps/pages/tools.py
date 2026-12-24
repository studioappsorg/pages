"""Show advanced tools (0.40): whether someone sees the parts of Pages most sites never need.

Those are Design visually, the section library, site values, Studio Apps, connections, redirects
and hooks. (Site values show anyway on a site that has some: templates bring their own, such as the
footer's text.) Hiding them only tidies the screens: nothing they do changes, and access.py still says
who may use them. Until a person chooses, they show on a site that already uses any of them, so an
upgrade never hides something in use.
"""

from __future__ import annotations

import json
import sqlite3


def choice(main: sqlite3.Connection, user_id: str) -> bool | None:
    row = main.execute("SELECT advanced_tools FROM users WHERE id = ?", (user_id,)).fetchone()
    return None if row is None or row["advanced_tools"] is None else bool(row["advanced_tools"])


def choose(main: sqlite3.Connection, user_id: str, on: bool) -> None:
    main.execute("UPDATE users SET advanced_tools = ? WHERE id = ?", (int(on), user_id))


def in_use(site: sqlite3.Connection, *, own_sections: bool) -> bool:
    """Whether the site uses any of them. `own_sections`: the install has added section layouts."""
    if own_sections:
        return True
    row = site.execute(
        "SELECT EXISTS (SELECT 1 FROM pages WHERE design IS NOT NULL)"
        " OR EXISTS (SELECT 1 FROM redirects WHERE kind = 'manual')"
        " OR EXISTS (SELECT 1 FROM hooks) OR EXISTS (SELECT 1 FROM connections)"
    ).fetchone()
    if row[0]:
        return True
    settings = json.loads(site.execute("SELECT settings FROM site").fetchone()["settings"] or "{}")
    apps = settings.get("integrations")
    linked = isinstance(apps, dict) and any(isinstance(a, dict) and a.get("url") for a in apps.values())
    return linked
