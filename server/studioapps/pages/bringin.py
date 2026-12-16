"""Pages' people for StudioHub's "Bring in existing contacts" (F10, design §12.1): everyone who
sent a message through a contact form on any of the account's sites, once each by email, with the
latest name and phone they gave."""

from __future__ import annotations

import json
from typing import Any

from .config import Settings
from .db import connect
from .home import _sites


def people_list(own: Settings, given: dict[str, Any]) -> dict[str, Any]:
    after = str(given.get("after") or "")[:320].lower()
    limit = max(1, min(int(given.get("limit") or 200), 500))
    found: dict[str, dict[str, str]] = {}
    main = connect(own.main_database)
    try:
        sites = _sites(own, main)
    finally:
        main.close()
    from .db import site_database

    for site in sites:
        conn = connect(site_database(own, site["id"]))
        try:
            rows = conn.execute("SELECT fields FROM messages ORDER BY received_at DESC").fetchall()
        finally:
            conn.close()
        for row in rows:
            try:
                fields = json.loads(row["fields"])
            except ValueError:
                continue
            email = str(fields.get("email") or "").strip().lower()
            if "@" not in email or " " in email:
                continue
            person = found.setdefault(email, {"email": email})
            for key in ("name", "phone"):
                value = str(fields.get(key) or "").strip()[:200]
                if value and key not in person:
                    person[key] = value  # newest first, so the latest wins
    emails = sorted(e for e in found if e > after)
    page = emails[:limit]
    return {"people": [found[e] for e in page], "next": page[-1] if len(emails) > limit else None}
