"""The site's frame: the navigation bar and footer (0.44).

Every page shows the same ones. Each page still keeps its own copies of the sections, so drawing,
versions and holding changes back work page by page as for any other section; this module keeps the
copies the same. A change on any page is spread to the others, and a page that gets its sections
from elsewhere (a template, an older version of itself) takes the site's.

What belongs to the frame is a section type's `placement`: header or footer.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
from collections.abc import Iterable, Mapping
from typing import Any

from . import versions, visual
from .config import Settings
from .db import now, transaction
from .ids import new_id
from .render.components import Library

log = logging.getLogger(__name__)

ENDS = ("header", "footer")
_FLAG = "shared_frame"

# A section of the frame without its id: (component, component version, values, variant).
Part = tuple[str, str | None, dict[str, Any], str | None]


def placements(library: Library) -> dict[str, str]:
    """The section types that belong to the frame, and where each goes."""
    return {c.id: c.placement for c in library.all() if c.placement in ENDS}


def _rows(conn: sqlite3.Connection, page_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        'SELECT id, component_id, component_version, "values", variant, sort FROM sections'
        " WHERE page_id = ? ORDER BY sort, id",
        (page_id,),
    ).fetchall()


def _part(row: sqlite3.Row) -> Part:
    return row["component_id"], row["component_version"], json.loads(row["values"] or "{}"), row["variant"]


def _frame(rows: Iterable[sqlite3.Row], ends: Mapping[str, str]) -> dict[str, list[Part]]:
    out: dict[str, list[Part]] = {end: [] for end in ENDS}
    for row in rows:
        if row["component_id"] in ends:
            out[ends[row["component_id"]]].append(_part(row))
    return out


def _bare(parts: Iterable[Part]) -> list[tuple[str, dict[str, Any], str | None]]:
    """What decides whether two copies are the same (not the version they were added at)."""
    return [(c, values, variant or None) for c, _, values, variant in parts]


def _set(conn: sqlite3.Connection, page_id: str, frame: Mapping[str, list[Part]], ends: Mapping[str, str]) -> bool:
    """Give a page this frame. Copies it already has keep their ids. True when something changed."""
    changed = _set_design(conn, page_id, frame, ends)
    rows = _rows(conn, page_id)
    own = _frame(rows, ends)
    if all(_bare(own[end]) == _bare(frame[end]) for end in ENDS):
        return changed
    spare = [r for r in rows if r["component_id"] in ends]
    main = [r["id"] for r in rows if r["component_id"] not in ends]
    order: dict[str, list[str]] = {}
    for end in ENDS:
        order[end] = []
        for component, version, values, variant in frame[end]:
            kept = next((r for r in spare if r["component_id"] == component), None)
            if kept is not None:
                spare.remove(kept)
                sid = str(kept["id"])
                conn.execute(
                    'UPDATE sections SET "values" = ?, variant = ? WHERE id = ?', (json.dumps(values), variant, sid)
                )
            else:
                sid = new_id("sec")
                conn.execute(
                    'INSERT INTO sections (id, page_id, component_id, component_version, "values", variant, sort)'
                    " VALUES (?, ?, ?, ?, ?, ?, 0)",
                    (sid, page_id, component, version, json.dumps(values), variant),
                )
            order[end].append(sid)
    for row in spare:
        conn.execute("DELETE FROM sections WHERE id = ?", (row["id"],))
    for sort, sid in enumerate([*order["header"], *main, *order["footer"]]):
        conn.execute("UPDATE sections SET sort = ? WHERE id = ?", (sort, sid))
    return True


# --------------------------------------------------------------------------- visual pages

_LIVE = re.compile(r"<div\b[^>]*\bdata-ps-live=\"[^\"]*\"[^>]*>\s*</div>")


def _design_frame(design: Mapping[str, Any], ends: Mapping[str, str]) -> dict[str, list[Part]]:
    out: dict[str, list[Part]] = {end: [] for end in ENDS}
    for s in visual.to_sections(dict(design)):
        if s.component_id in ends:
            out[ends[s.component_id]].append((s.component_id, None, s.values, s.variant))
    return out


def _node(part: Part) -> dict[str, Any]:
    component, _, values, variant = part
    attributes = {"data-ps-live": component, "data-ps-values": json.dumps(values)}
    if variant:
        attributes["data-ps-variant"] = variant
    return {"type": "ps-live", "attributes": attributes}


def _set_design(
    conn: sqlite3.Connection, page_id: str, frame: Mapping[str, list[Part]], ends: Mapping[str, str]
) -> bool:
    """The same for a visual page's design: its HTML, and the project the visual editor opens."""
    row = conn.execute("SELECT design FROM pages WHERE id = ?", (page_id,)).fetchone()
    if row is None or not row["design"]:
        return False
    design = json.loads(row["design"])
    own = _design_frame(design, ends)
    if all(_bare(own[end]) == _bare(frame[end]) for end in ENDS):
        return False

    def drop(match: re.Match[str]) -> str:
        found = visual.live_component(match.group(0))
        return "" if found in ends else match.group(0)

    top, bottom = (
        "\n".join(visual.live_placeholder(c, values, variant) for c, _, values, variant in frame[end]) for end in ENDS
    )
    middle = _LIVE.sub(drop, str(design.get("html") or "")).strip("\n")
    design["html"] = "\n".join(p for p in (top, middle, bottom) if p)
    for page in (design.get("project") or {}).get("pages") or []:
        for canvas in page.get("frames") or []:
            root = canvas.get("component")
            if isinstance(root, dict) and isinstance(root.get("components"), list):
                rest = [n for n in root["components"] if not (isinstance(n, dict) and _live_id(n) in ends)]
                root["components"] = [*map(_node, frame["header"]), *rest, *map(_node, frame["footer"])]
    conn.execute("UPDATE pages SET design = ? WHERE id = ?", (json.dumps(design), page_id))
    return True


def _live_id(node: Mapping[str, Any]) -> str:
    attributes = node.get("attributes")
    return str(attributes.get("data-ps-live") or "") if isinstance(attributes, Mapping) else ""


def from_design(conn: sqlite3.Connection, page_id: str, ends: Mapping[str, str]) -> None:
    """After a visual page is saved: its own copies follow its design, ready to spread. A header or
    footer taken off the canvas comes back: pages always show them."""
    row = conn.execute("SELECT design FROM pages WHERE id = ?", (page_id,)).fetchone()
    if row is not None and row["design"]:
        with transaction(conn):
            drawn, own = _design_frame(json.loads(row["design"]), ends), _frame(_rows(conn, page_id), ends)
            _set(conn, page_id, {end: drawn[end] or own[end] for end in ENDS}, ends)


# --------------------------------------------------------------------------- keeping them the same


def _pages(conn: sqlite3.Connection) -> list[str]:
    """Every page, the home page first: it's the one others take the frame from."""
    return [r["id"] for r in conn.execute("SELECT id FROM pages ORDER BY slug != '/', sort, title")]


def spread(conn: sqlite3.Connection, page_id: str, ends: Mapping[str, str]) -> int:
    """Give every other page this page's frame. How many changed."""
    with transaction(conn):
        frame = _frame(_rows(conn, page_id), ends)
        _set_design(conn, page_id, frame, ends)
        changed = [p for p in _pages(conn) if p != page_id and _set(conn, p, frame, ends)]
        conn.executemany("UPDATE pages SET updated_at = ? WHERE id = ?", [(now(), p) for p in changed])
    return len(changed)


def adopt(conn: sqlite3.Connection, page_ids: Iterable[str], ends: Mapping[str, str]) -> None:
    """Give these pages the site's frame, taken from the other pages. Where the site has no
    navigation bar (or footer) left, theirs becomes everyone's: that's how a deleted one comes back
    from a page's history."""
    wanted = list(page_ids)
    with transaction(conn):
        pages = _pages(conn)
        source = next((p for p in pages if p not in wanted), None)
        frame = _frame(_rows(conn, source) if source else [], ends)
        for page_id in wanted:
            own = _frame(_rows(conn, page_id), ends)
            for end in ENDS:
                frame[end] = frame[end] or own[end]
        changed = [p for p in pages if _set(conn, p, frame, ends)]
        conn.executemany("UPDATE pages SET updated_at = ? WHERE id = ?", [(now(), p) for p in changed])


def settle(conn: sqlite3.Connection, ends: Mapping[str, str]) -> bool:
    """Once for each site: one frame on every page. It's the home page's; where that has no
    navigation bar (or footer), the first page's that has one. A page that changes keeps how it was
    in its history. True when this site hadn't been done before."""
    site = conn.execute("SELECT settings FROM site").fetchone()
    settings = json.loads((site["settings"] if site else None) or "{}")
    if site is None or settings.get(_FLAG):
        return False
    pages = _pages(conn)
    for page_id in pages:
        from_design(conn, page_id, ends)
    with transaction(conn):
        frame: dict[str, list[Part]] = {end: [] for end in ENDS}
        for page_id in pages:
            own = _frame(_rows(conn, page_id), ends)
            for end in ENDS:
                frame[end] = frame[end] or own[end]
        for page_id in pages:
            before = versions.page_state(conn, page_id)
            if _set(conn, page_id, frame, ends):
                versions.keep(conn, "page", page_id, "edited", content=before)
                conn.execute("UPDATE pages SET updated_at = ? WHERE id = ?", (now(), page_id))
        settings[_FLAG] = True
        conn.execute("UPDATE site SET settings = ?", (json.dumps(settings),))
    return True


def settle_site(settings: Settings, site_id: str, core: Library) -> bool:
    from .sites import site_db
    from .templates import site_library

    with site_db(settings, site_id) as conn:
        return settle(conn, placements(site_library(conn, core)))


def settle_all(settings: Settings, core: Library) -> None:
    """At start-up: sites from before 0.44 (a site that can't be read is left for its own pages to say so)."""
    from .sites import list_sites

    for site in list_sites(settings):
        try:
            settle_site(settings, site["id"], core)
        except Exception:
            log.exception("Couldn't share the header and footer of site %s", site["id"])
