"""Sites: creating them (from a template folder in 0.1), listing them, and reading one back in
the shape the renderer wants.

Each site has its own folder, `sites/<site id>/`, holding `site.db` and `assets/` (the images and
files its pages use).
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import versions
from .config import Settings
from .db import connect, migrate_database, now, site_database, site_folder, transaction
from .ids import new_id
from .render.items import CollectionData, ItemData
from .render.page import PageData, SectionData, SiteData


class NotFound(LookupError):
    pass


_SITE_COLUMNS = "id, name, created_at, updated_at"


@contextmanager
def main_db(settings: Settings) -> Iterator[sqlite3.Connection]:
    conn = connect(settings.main_database)
    try:
        yield conn
    finally:
        conn.close()


_INSTEAD: ContextVar[tuple[str, Path] | None] = ContextVar("instead", default=None)


@contextmanager
def use_database(site_id: str, path: Path) -> Iterator[None]:
    """While this is open, read the site from another copy of its database (shop.py builds the site
    again from what was last published)."""
    token = _INSTEAD.set((site_id, path))
    try:
        yield
    finally:
        _INSTEAD.reset(token)


@contextmanager
def site_db(settings: Settings, site_id: str) -> Iterator[sqlite3.Connection]:
    instead = _INSTEAD.get()
    path = instead[1] if instead and instead[0] == site_id else site_database(settings, site_id)
    if not path.is_file():
        raise NotFound(site_id)
    conn = connect(path)
    try:
        yield conn
    finally:
        conn.close()


def list_sites(settings: Settings, user_id: str | None = None) -> list[dict[str, Any]]:
    """Every site, each with `role` "owner"; or, for a user, the sites they've been given, with
    their role on each (access.py)."""
    with main_db(settings) as conn:
        if user_id is None:
            rows = conn.execute(f"SELECT {_SITE_COLUMNS}, 'owner' AS role FROM sites ORDER BY created_at").fetchall()
        else:
            rows = conn.execute(
                f"SELECT {', '.join('sites.' + c.strip() for c in _SITE_COLUMNS.split(','))}, site_members.role"
                " FROM sites JOIN site_members ON site_members.site_id = sites.id AND site_members.user_id = ?"
                " ORDER BY sites.created_at",
                (user_id,),
            ).fetchall()
    return [dict(r) for r in rows]


def get_site(settings: Settings, site_id: str) -> dict[str, Any]:
    with main_db(settings) as conn:
        row = conn.execute(f"SELECT {_SITE_COLUMNS} FROM sites WHERE id = ?", (site_id,)).fetchone()
    if row is None:
        raise NotFound(site_id)
    return dict(row)


def assets_dir(settings: Settings, site_id: str) -> Path:
    return site_folder(settings, site_id) / "assets"


def create_from_template_folder(settings: Settings, folder: Path, name: str | None = None) -> str:
    """Make a new site from an unpacked template (its template.json and assets/).

    Starter templates ship with the app and are trusted; zips from elsewhere go through the
    checked importer (0.4) before they reach here.
    """
    template = json.loads((folder / "template.json").read_text(encoding="utf-8"))
    if template.get("format") != "studiosite/1":
        raise ValueError("Not a studiosite/1 template")
    from .media import add_dark_images
    from .templates import store_components

    site_id = new_id("site")
    globals_ = template.get("globals") or {}
    site_name = name or str(globals_.get("siteName") or template.get("name") or "New site")
    stamp = now()

    migrate_database(site_database(settings, site_id), settings, "studioapps.pages.migrations", site_id)
    if (folder / "assets").is_dir():
        shutil.copytree(folder / "assets", assets_dir(settings, site_id))
    else:
        assets_dir(settings, site_id).mkdir(parents=True, exist_ok=True)

    conn = connect(site_database(settings, site_id))
    try:
        with transaction(conn):
            conn.execute(
                "INSERT INTO site (id, name, template_id, template_version, theme, globals, settings,"
                " updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    site_id,
                    site_name,
                    template.get("id"),
                    template.get("version"),
                    json.dumps(template.get("theme") or {}),
                    json.dumps(globals_),
                    json.dumps({"globals_schema": template.get("globalsSchema") or []}),
                    stamp,
                ),
            )
            store_components(conn, template.get("components") or [])
            add_dark_images(conn, template.get("darkImages") or {})
            for sort, page in enumerate(template.get("pages") or []):
                conn.execute(
                    "INSERT INTO pages (id, slug, title, seo, is_item_template, sort, status, updated_at, design)"
                    " VALUES (?, ?, ?, ?, ?, ?, 'published', ?, ?)",
                    (
                        page["id"],
                        page["slug"],
                        page.get("title") or page["id"],
                        json.dumps(page.get("seo") or {}),
                        1 if page.get("template") else 0,
                        sort,
                        stamp,
                        json.dumps(page["design"]) if page.get("design") else None,
                    ),
                )
                for s_sort, section in enumerate(page.get("sections") or []):
                    conn.execute(
                        "INSERT INTO sections (id, page_id, component_id, component_version,"
                        ' "values", variant, sort) VALUES (?, ?, ?, ?, ?, ?, ?)',
                        (
                            new_id("sec"),
                            page["id"],
                            section["component"],
                            section.get("version"),
                            json.dumps(section.get("values") or {}),
                            section.get("variant"),
                            s_sort,
                        ),
                    )
            for collection in template.get("collections") or []:
                _add_collection(conn, collection, stamp)
    finally:
        conn.close()

    with main_db(settings) as main, transaction(main):
        main.execute(
            "INSERT INTO sites (id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (site_id, site_name, stamp, stamp),
        )
    return site_id


def _add_collection(conn: sqlite3.Connection, collection: dict[str, Any], stamp: str) -> None:
    """A template's collection, and its items, into a new site (the template was checked on install)."""
    definition = {key: collection[key] for key in ("path", "sort", "feed", "fields", "itemPage", "indexPage", "preset")}
    conn.execute(
        "INSERT INTO collections (id, name, definition) VALUES (?, ?, ?)",
        (collection["id"], collection["name"], json.dumps(definition)),
    )
    for item in collection.get("items") or []:
        conn.execute(
            'INSERT INTO items (id, collection_id, slug, "values", status, published_at, created_at, updated_at)'
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (new_id("itm", 10), collection["id"], item["slug"], json.dumps(item["values"]), item["status"],
             item.get("published_at"), stamp, stamp),
        )  # fmt: skip


SAMPLE_TEMPLATE = "org.studioapps.templates.product-site"


def seed_sample(settings: Settings) -> str | None:
    """On a fresh install, a sample site to look at, made from the Product site starter."""
    from .templates import template_folder

    if not settings.seed_sample or list_sites(settings):
        return None
    try:
        folder = template_folder(settings, SAMPLE_TEMPLATE)
    except LookupError:
        return None
    return create_from_template_folder(settings, folder)


# --------------------------------------------------------------------------- reading


def _page(row: sqlite3.Row) -> PageData:
    return PageData(
        id=row["id"],
        slug=row["slug"],
        title=row["title"],
        seo=json.loads(row["seo"] or "{}"),
        item_template=bool(row["is_item_template"]),
        status=row["status"],
        blog=json.loads(row["blog"] or "{}") if "blog" in row.keys() else {},  # noqa: SIM118 (a Row: `in` checks values)
    )


def load_collections(conn: sqlite3.Connection) -> list[CollectionData]:
    out = []
    for row in conn.execute("SELECT * FROM collections"):
        d = json.loads(row["definition"] or "{}")
        items = [
            ItemData(
                r["id"], r["slug"], json.loads(r["values"] or "{}"), r["status"], r["published_at"], r["downloads"]
            )
            for r in conn.execute("SELECT * FROM items WHERE collection_id = ?", (row["id"],))
        ]
        out.append(CollectionData(row["id"], row["name"], d.get("path", "/"), d.get("sort", "-date"),
                                  bool(d.get("feed")), list(d.get("fields") or []), d.get("itemPage"), items))  # fmt: skip
    return out


def _fetcher(settings: Settings, site_id: str) -> Any:
    """Calls a site's connections for sections filled from an API (cached per connection)."""

    def fetch(name: str, path: str, query: str) -> Any:
        from .connections import fetch_json

        with site_db(settings, site_id) as conn:
            return fetch_json(conn, settings.data_dir, site_id, name, path, query, private_ok=not settings.hub)

    return fetch


def load_site(settings: Settings, site_id: str) -> SiteData:
    from .integrations import render_links  # integrations → editing → sites
    from .media import dark_images
    from .shop import add_to  # shop → collections → editing → sites

    with site_db(settings, site_id) as conn:
        site = conn.execute("SELECT name, theme, globals, settings FROM site").fetchone()
        pages = conn.execute(
            "SELECT id, slug, title, seo, is_item_template, status, blog FROM pages ORDER BY sort, title"
        ).fetchall()
        library = media_lookup(conn)
        dark = dark_images(conn)
        collections = load_collections(conn)
    if site is None:
        raise NotFound(site_id)
    settings_json = json.loads(site["settings"] or "{}")
    library = {**template_images(assets_dir(settings, site_id)), **library}
    data = SiteData(
        name=site["name"],
        theme=json.loads(site["theme"] or "{}"),
        globals=json.loads(site["globals"] or "{}"),
        pages=[_page(p) for p in pages],
        globals_schema=list(settings_json.get("globals_schema") or []),
        apps=render_links(settings_json),
        fetch_origins=list((settings_json.get("api") or {}).get("fetchOrigins") or []),
        fetch=_fetcher(settings, site_id),
        media=library,
        dark_images=dark,
        collections=collections,
    )
    add_to(data, settings, site_id, settings_json)
    return data


def media_lookup(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    rows = conn.execute("SELECT path, width, height, alt, variants, mime, size, pages FROM media").fetchall()
    return {
        r["path"]: {"path": r["path"], "width": r["width"], "height": r["height"], "alt": r["alt"],
                    "variants": json.loads(r["variants"] or "[]"), "mime": r["mime"], "size": r["size"],
                    "pages": r["pages"]}
        for r in rows
    }  # fmt: skip


@lru_cache(maxsize=4096)
def _image_size(path: str, mtime: float) -> tuple[int, int] | None:
    from PIL import Image

    try:
        with Image.open(path) as im:
            return im.width, im.height
    except OSError:
        return None


def template_images(folder: Path) -> dict[str, dict[str, Any]]:
    """The sizes of a template's own images (assets/…), so pages can reserve their space."""
    out: dict[str, dict[str, Any]] = {}
    for path in folder.rglob("*") if folder.is_dir() else []:
        if path.suffix.lower() in {".webp", ".png", ".jpg", ".jpeg", ".gif", ".avif"} and path.is_file():
            size = _image_size(str(path), path.stat().st_mtime)
            if size:
                rel = "assets/" + path.relative_to(folder).as_posix()
                out[rel] = {"path": rel, "width": size[0], "height": size[1], "alt": "", "variants": [],
                            "mime": "image/*", "size": path.stat().st_size, "pages": None}  # fmt: skip
    return out


def media_dir(settings: Settings, site_id: str) -> Path:
    return site_folder(settings, site_id) / "media"


def page_by_slug(site: SiteData, slug: str) -> PageData:
    wanted = "/" + slug.strip("/") if slug.strip("/") else "/"
    for page in site.pages:
        if page.slug == wanted and not page.item_template:
            return page
    raise NotFound(wanted)


def find_address(site: SiteData, path: str, include_drafts: bool) -> tuple[str, Any, Any]:
    """What lives at an address: ("page", page, None), ("item", item page, (collection, item)),
    ("feed", collection, None) or ("archive", blog page, archive) for a category or tag page.
    Raises NotFound."""
    wanted = "/" + path.strip("/") if path.strip("/") else "/"
    try:
        return "page", page_by_slug(site, wanted), None
    except NotFound:
        pass
    for collection in site.collections:
        if wanted == f"{collection.path}/feed.xml" and collection.feed:
            return "feed", collection, None
        if wanted.startswith(collection.path + "/") and collection.item_page:
            slug = wanted[len(collection.path) + 1 :]
            from .render.items import visible

            pool = collection.items if include_drafts else visible(collection)
            item = next((i for i in pool if i.slug == slug), None)
            if item is not None:
                return "item", page_by_id(site, collection.item_page), (collection, item)
    from .render.posts import archive_pages

    for path, page, archive in archive_pages(site, drafts=include_drafts):
        if path == wanted:
            return "archive", page, archive
    raise NotFound(wanted)


def page_by_id(site: SiteData, page_id: str) -> PageData:
    for page in site.pages:
        if page.id == page_id:
            return page
    raise NotFound(page_id)


def load_sections(settings: Settings, site_id: str, page_id: str, *, own: bool = False) -> list[SectionData]:
    """What the page draws. A visual page's come from its design (visual.py), unless `own`: then
    the page's own sections, which it keeps for going back to them."""
    with site_db(settings, site_id) as conn:
        if not own:
            row = conn.execute("SELECT design FROM pages WHERE id = ?", (page_id,)).fetchone()
            if row is not None and row["design"]:
                from .visual import to_sections

                return to_sections(json.loads(row["design"]))
        rows = conn.execute(
            'SELECT id, component_id, "values", variant FROM sections WHERE page_id = ? ORDER BY sort',
            (page_id,),
        ).fetchall()
    return [
        SectionData(
            id=r["id"],
            component_id=r["component_id"],
            values=json.loads(r["values"] or "{}"),
            variant=r["variant"],
        )
        for r in rows
    ]


def page_summaries(settings: Settings, site_id: str) -> list[dict[str, Any]]:
    from .editing import pages_in_use  # editing → sites

    with site_db(settings, site_id) as conn:
        rows = conn.execute(
            "SELECT p.id, p.slug, p.title, p.status, p.is_item_template, p.updated_at, p.design IS NOT NULL AS visual,"
            " p.hold,"
            " (SELECT COUNT(*) FROM sections s WHERE s.page_id = p.id) AS section_count"
            " FROM pages p ORDER BY p.sort, p.title"
        ).fetchall()
        changed = versions.changed_ids(conn)["page"]
        in_use = pages_in_use(conn)
    return [
        dict(r) | {"is_item_template": bool(r["is_item_template"]), "visual": bool(r["visual"]), "hold": bool(r["hold"]),
                   "changed": r["id"] in changed} | ({"used_by": in_use[r["id"]]} if r["id"] in in_use else {})
        for r in rows
    ]  # fmt: skip
