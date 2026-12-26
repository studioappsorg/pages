"""Shop on a site (0.47): its products, a cart, and the checkout in the site's own design.

A site connected to Shop (Settings → Studio Apps) keeps a copy of what's on sale in
`<site>/shop.json`, with the pictures in `media/shop/`, so pages are drawn and published without
asking Shop, and the site works when Shop doesn't. The copy is brought up to date when something
changes in Shop (it posts to the site's own `/_ps/shop`, signed), every hour, and before publishing.

- The products are a collection of the site's, made here rather than kept in its database: the
  Shop page lists them and the Product page shows each one, at `/shop/<product>`, the way a blog's
  posts have a list and a page.
- When products change on a published site, it's built again from what was last published
  (`published.db`, kept by every publish), so nobody's unfinished edits go live with a new price.
- Each publish sends Shop the site's look (its styles, navigation bar and footer, with whole
  addresses), and Shop draws its cart and checkout inside it.

The API key stays on the server. The cart is asked for by the visitor's browser (render/shop.js),
through Shop's public cart addresses, which need no key and answer only connected sites.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import html
import json
import logging
import re
import shutil
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from . import __version__, integrations
from .collections import _add_sections, _frame, _page
from .config import Settings
from .db import now, site_folder, transaction
from .editing import Conflict
from .integrations import AppError
from .render.components import Library
from .render.fields import render_markdown, resolve_stored
from .render.items import CollectionData, ItemData
from .render.page import PageData, PublishInfo, SiteData, render_page
from .render.placeholders import Markup

log = logging.getLogger("pages")

ID = "shop"
CHECK_SECONDS = 3600
"""How often a site asks Shop what's changed, in case a message was lost."""
MOST = 25_000_000

_PICTURE = re.compile(r"^pic_[0-9A-Z]{26}$")
_IN_WRITING = re.compile(r"\]\((https?://[^\s)]+)/pic/(pic_[0-9A-Z]{26})\)")

Call = Callable[[str, str, str, Any], tuple[int, bytes]]
"""(method, url, api key, JSON or None) → (status, body). Swapped out in tests."""


def _call(method: str, url: str, key: str, body: Any) -> tuple[int, bytes]:
    headers = {"Accept": "application/json", "User-Agent": f"Pages/{__version__}"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as reply:
            return reply.status, reply.read(MOST)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(10_000)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise AppError(f"Couldn't reach Shop: {getattr(exc, 'reason', exc)}") from None


call: Call = _call


def _json(method: str, link: dict[str, Any], path: str, body: Any = None) -> Any:
    status, raw = call(method, str(link["url"]).rstrip("/") + path, str(link.get("key") or ""), body)
    if status in (401, 403):
        raise AppError("Shop didn't accept the API key. It needs to be able to make changes.", 409)
    try:
        answer = json.loads(raw)
    except ValueError:
        answer = None
    if status >= 300 or answer is None:
        said = str(answer.get("title") or "") if isinstance(answer, dict) else ""
        raise AppError(said or f"Shop answered {status}. Is the address right?")
    return answer


# --------------------------------------------------------------------------- what a site keeps


def _settings(conn: sqlite3.Connection) -> dict[str, Any]:
    raw: dict[str, Any] = json.loads(conn.execute("SELECT settings FROM site").fetchone()["settings"] or "{}")
    return raw


def own(raw: dict[str, Any]) -> dict[str, Any]:
    """The site's own shop settings: its Shop and Product pages, whether the cart shows, and the
    secret Shop's messages are signed with."""
    found = raw.get("shop")
    return dict(found) if isinstance(found, dict) else {}


def change(conn: sqlite3.Connection, **values: Any) -> dict[str, Any]:
    """Call inside a transaction."""
    raw = _settings(conn)
    raw["shop"] = {**own(raw), **values}
    conn.execute("UPDATE site SET settings = ?", (json.dumps(raw),))
    return dict(raw["shop"])


def _file(settings: Settings, site_id: str) -> Path:
    return site_folder(settings, site_id) / "shop.json"


def copy_of(settings: Settings, site_id: str) -> dict[str, Any]:
    """What's on sale, as last heard. {} before the first time."""
    try:
        found = json.loads(_file(settings, site_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


# --------------------------------------------------------------------------- bringing it up to date


def _picture(link: dict[str, Any], folder: Path, picture: Any) -> dict[str, Any] | None:
    """One picture's files, fetched if they aren't here, as the media library would describe it."""
    if not isinstance(picture, dict) or not _PICTURE.match(str(picture.get("id") or "")):
        return None
    base = str(link["store"]).rstrip("/")
    widths = sorted({int(w) for w in re.findall(r"/(\d{2,5})\.webp", str(picture.get("srcset") or ""))})
    widths = widths or [int(picture.get("width") or 0)]
    kept: list[dict[str, Any]] = []
    for width in widths:
        rel = f"{picture['id']}/{width}.webp"
        target = folder / rel
        if not target.is_file():
            status, data = call("GET", f"{base}/pic/{rel}", "", None)
            if status != 200 or data[:4] != b"RIFF":
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        kept.append({"path": f"media/shop/{rel}", "width": width})
    if not kept:
        return None
    return {
        "path": kept[-1]["path"], "width": int(picture.get("width") or 0), "height": int(picture.get("height") or 0),
        "alt": str(picture.get("alt") or "")[:300], "variants": kept[:-1], "mime": "image/webp", "size": 0, "pages": None,
        "small": next((k["path"] for k in kept if k["width"] >= 320), kept[-1]["path"]),
    }  # fmt: skip


def _written_pictures(link: dict[str, Any], folder: Path, text: str) -> str:
    """Pictures in a description, kept with the site too."""
    base = str(link["store"]).rstrip("/")

    def one(m: re.Match[str]) -> str:
        if m.group(1).rstrip("/") != base:
            return m.group(0)
        target = folder / m.group(2) / "written.webp"
        if not target.is_file():
            status, data = call("GET", f"{base}/pic/{m.group(2)}", "", None)
            if status != 200 or data[:4] != b"RIFF":
                return m.group(0)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        return f"](media/shop/{m.group(2)}/written.webp)"

    return _IN_WRITING.sub(one, text)


def _product(link: dict[str, Any], folder: Path, p: dict[str, Any]) -> dict[str, Any]:
    pictures = []
    for x in p.get("pictures") or []:
        made = _picture(link, folder, x)
        if made is not None:
            dark = _picture(link, folder, x.get("dark"))
            pictures.append(made | {"dark": dark})
    keep = ("id", "slug", "name", "summary", "category", "label", "price", "price_text", "status", "join_url", "url", "asks", "personal", "note", "updated_at")  # fmt: skip
    return {
        **{k: p.get(k) for k in keep},
        "description": _written_pictures(link, folder, str(p.get("description") or "")),
        "sections": [s for s in p.get("sections") or [] if isinstance(s, dict)],
        "pictures": pictures,
    }


_busy: dict[str, threading.Lock] = {}


def sync(settings: Settings, site_id: str) -> bool:
    """Ask Shop what's on sale and keep it. True when it's different from before."""
    from .sites import media_dir, site_db

    with _busy.setdefault(f"{settings.data_dir}/{site_id}", threading.Lock()):
        with site_db(settings, site_id) as conn:
            link = integrations.link(conn, ID)
        if not link.get("url") or not link.get("key"):
            return False
        answer = _json("GET", link, "/api/v1/catalogue")
        store = str(answer.get("store") or "")
        if urlsplit(store).scheme not in ("http", "https"):
            raise AppError("Shop's answer wasn't what Pages expected. Is it up to date?")
        link["store"] = store
        folder = media_dir(settings, site_id) / "shop"
        fresh = {
            "store": store, "currency": str(answer.get("currency") or ""), "categories": answer.get("categories") or [],
            "products": [
                _product(link, folder, p) for p in answer.get("data") or [] if isinstance(p, dict) and p.get("slug")
            ],
        }  # fmt: skip
        before = copy_of(settings, site_id)
        changed = {k: before.get(k) for k in fresh} != fresh
        path = _file(settings, site_id)
        partial = path.with_name(".shop.json.tmp")
        partial.write_text(json.dumps({**fresh, "at": now()}), encoding="utf-8")
        partial.replace(path)
        if changed:
            _tidy(folder, fresh)
        return changed


def _tidy(folder: Path, fresh: dict[str, Any]) -> None:
    """Pictures of things no longer sold, a day after they were last fetched."""
    said = json.dumps(fresh)
    for old in folder.iterdir() if folder.is_dir() else []:
        if old.is_dir() and old.name not in said and old.stat().st_mtime < time.time() - 86_400:
            shutil.rmtree(old, ignore_errors=True)


# --------------------------------------------------------------------------- connecting


def connect(settings: Settings, site_id: str, core: Library) -> dict[str, Any]:
    """After the address and key are checked: fetch the products, make the site's Shop and Product
    pages the first time, and tell Shop about the site. Returns what the settings screen shows."""
    from .sites import site_db
    from .templates import site_library

    sync(settings, site_id)
    with site_db(settings, site_id) as conn:
        library = site_library(conn, core)
        _make_pages(conn, {c.id: c.placement for c in library.all()})
    problem = ""
    try:
        send_look(settings, site_id, core)
    except AppError as exc:
        problem = exc.message
    return view(settings, site_id) | {"problem": problem}


def _make_pages(conn: sqlite3.Connection, placements: dict[str, str]) -> None:
    with transaction(conn):
        have = {r["id"] for r in conn.execute("SELECT id FROM pages")}
        mine = own(_settings(conn))
        header, footer = _frame(conn, placements)
        top = [(r["component_id"], json.loads(r["values"]), r["variant"]) for r in header]
        bottom = [(r["component_id"], json.loads(r["values"]), r["variant"]) for r in footer]
        if mine.get("index") not in have:
            mine["index"] = _page(conn, "/shop", "Shop", False)
            _add_sections(conn, mine["index"], [
                *top, ("core/page-header", {"heading": "Shop"}, None), ("core/shop-products", {"heading": ""}, None), *bottom,
            ])  # fmt: skip
        if mine.get("item") not in have:
            mine["item"] = _page(conn, "/shop/item-template", "Shop: each product", True)
            _add_sections(conn, mine["item"], [*top, ("core/shop-product", {}, None), *bottom])
        change(conn, index=mine["index"], item=mine["item"], cart=mine.get("cart", True))


def view(settings: Settings, site_id: str) -> dict[str, Any]:
    from .publish import read_settings
    from .sites import site_db

    with site_db(settings, site_id) as conn:
        mine, address = own(_settings(conn)), read_settings(conn)["url"]
    copy = copy_of(settings, site_id)
    return {
        "cart": mine.get("cart", True), "products": len(copy.get("products") or []), "at": copy.get("at"),
        "address": address, "joined": bool(mine.get("secret")) and mine.get("joined") == address, "page": mine.get("index") or "",
    }  # fmt: skip


# --------------------------------------------------------------------------- the products as a collection


def _table(content: dict[str, Any]) -> str:
    esc = html.escape
    columns = [str(c) for c in content.get("columns") or []]
    head = "".join(f'<th scope="col">{esc(c)}</th>' for c in columns)
    rows = "".join(
        "<tr>" + "".join(f'<th scope="row">{esc(str(c))}</th>' if n == 0 else f"<td>{esc(str(c))}</td>" for n, c in enumerate(row)) + "</tr>"
        for row in content.get("rows") or [] if isinstance(row, list)
    )  # fmt: skip
    note = str(content.get("note") or "").strip()
    return (
        '<div class="ps-table"><table>' + (f"<thead><tr>{head}</tr></thead>" if any(columns) else "")
        + f"<tbody>{rows}</tbody></table></div>" + (f'<p class="ps-muted">{esc(note)}</p>' if note else "")
    )  # fmt: skip


def _body(section: dict[str, Any], resolve: Callable[[str], str]) -> Markup:
    raw = section.get("content")
    content: dict[str, Any] = raw if isinstance(raw, dict) else {}
    if section.get("kind") == "table":
        return Markup(_table(content))
    if section.get("kind") == "files":
        links = "".join(
            f'<li><a href="{html.escape(str(f.get("url")))}" target="_blank" rel="noopener">{html.escape(str(f.get("title") or "File"))}</a></li>'
            for f in content.get("files") or [] if isinstance(f, dict) and str(f.get("url") or "").startswith(("https://", "http://"))
        )  # fmt: skip
        return Markup(f"<ul>{links}</ul>")
    return resolve_stored(render_markdown(str(content.get("body") or "")), resolve)


def product_values(p: dict[str, Any], origin: str) -> Callable[[str, Callable[[str], str]], dict[str, Any]]:
    """A product's values for sections, once a page says where addresses point: (its page, resolve)."""

    def values(url: str, resolve: Callable[[str], str]) -> dict[str, Any]:
        pictures = [
            {"src": resolve(x["path"]), "small": resolve(x["small"]), "alt": x["alt"], "width": x["width"], "height": x["height"]}
            for x in p.get("pictures") or []
        ]  # fmt: skip
        on_shop = str(p.get("url") or "")
        joins = str(p.get("join_url") or "")
        return {
            "id": p["id"], "slug": p["slug"], "title": p.get("name") or "", "summary": p.get("summary") or "", "url": resolve(url),
            "price": p.get("price_text") if p.get("price") else "Free", "label": p.get("label") or "", "category": p.get("category") or "",
            "joinUrl": joins, "soldOut": not joins and p.get("status") == "sold_out", "canBuy": not joins and p.get("status") == "live",
            # Where Add to cart goes without JavaScript: the product in Shop, in this site's look.
            "buyUrl": on_shop + (f"?site={quote(origin, safe='')}" if origin else ""),
            "note": p.get("note") or "", "asks": bool(p.get("asks")), "personal": bool(p.get("personal")),
            "picture": pictures[0]["src"] if pictures else "", "pictureAlt": pictures[0]["alt"] if pictures else "",
            "pictures": pictures, "manyPictures": len(pictures) > 1, "initial": str(p.get("name") or "•")[:1].upper(),
            "description": resolve_stored(render_markdown(str(p.get("description") or "")), resolve),
            "sections": [{"title": s.get("title") or "", "body": _body(s, resolve)} for s in p.get("sections") or []],
            "_coverPath": (p.get("pictures") or [{}])[0].get("path", ""),
        }  # fmt: skip

    return values


def add_to(site: SiteData, settings: Settings, site_id: str, raw: dict[str, Any]) -> None:
    """Put the shop into a site that's about to be drawn (sites.load_site)."""
    if ID not in site.apps:
        return
    mine, copy = own(raw), copy_of(settings, site_id)
    origin = str((raw.get("publishing") or {}).get("url") or "")
    index = next((p for p in site.pages if p.id == mine.get("index")), None)
    items = []
    start = datetime(2020, 1, 1, tzinfo=UTC)
    products = copy.get("products") or []
    for n, p in enumerate(products):
        # Newest first is the order lists use, so the first product is given the latest date.
        stamp = (start + timedelta(minutes=len(products) - n)).isoformat()
        kept = {"title": p.get("name"), "summary": p.get("summary"), "category": p.get("category"), "updated": p.get("updated_at"),
                "cover": (p.get("pictures") or [{}])[0].get("path", "")}  # fmt: skip
        items.append(
            ItemData(str(p["id"]), str(p["slug"]), kept, "published", stamp, draw=product_values(p, origin)),
        )
        for x in p.get("pictures") or []:
            site.media[x["path"]] = {k: x[k] for k in ("path", "width", "height", "alt", "variants", "mime", "size", "pages")}  # fmt: skip
            if x.get("dark"):
                site.media[x["dark"]["path"]] = {k: x["dark"][k] for k in ("path", "width", "height", "alt", "variants", "mime", "size", "pages")}  # fmt: skip
                site.dark_images[x["path"]] = x["dark"]["path"]
    item_page = mine.get("item") if any(p.id == mine.get("item") for p in site.pages) else None
    path = index.slug if index is not None and index.slug != "/" else "/shop"
    fields = [{"key": "title", "type": "text"}, {"key": "summary", "type": "text"}, {"key": "category", "type": "text"}]
    site.collections.append(CollectionData(ID, "Shop", path, "-date", False, fields, item_page, items))
    store = str(copy.get("store") or "")
    site.shop = {
        "store": store, "cart": f"{store}/cart" + (f"?site={quote(origin, safe='')}" if origin else "") if store and mine.get("cart", True) else "",
    }  # fmt: skip


# --------------------------------------------------------------------------- the site's look, for Shop


def _font(settings: Settings, site_id: str, resolve: Callable[[str], str]) -> Callable[[str], str]:
    """A theme's font files as data: addresses. A browser won't take another site's fonts."""
    from .sites import assets_dir, media_dir

    def one(url: str) -> str:
        clean = url.lstrip("/")
        for prefix, folder in (("assets/", assets_dir(settings, site_id)), ("media/", media_dir(settings, site_id))):
            file = folder / clean.removeprefix(prefix)
            if clean.startswith(prefix) and file.suffix == ".woff2" and file.is_file() and file.resolve().is_relative_to(folder.resolve()):  # fmt: skip
                return "data:font/woff2;base64," + base64.b64encode(file.read_bytes()).decode()
        return resolve(url)

    return one


def look(settings: Settings, site_id: str, core: Library) -> dict[str, Any] | None:
    """The site's styles, and what's above and below the main part of its pages, with whole
    addresses. None until the site has an address."""
    from .publish import read_settings
    from .sites import load_sections, load_site, site_db
    from .templates import site_library

    with site_db(settings, site_id) as conn:
        origin = str(read_settings(conn)["url"])
        library = site_library(conn, core)
    if not origin:
        return None
    site = load_site(settings, site_id)
    home = next((p for p in site.pages if p.slug == "/"), None)
    frame = [
        s for s in (load_sections(settings, site_id, home.id) if home else [])
        if (c := library.get(s.component_id)) and c.placement in ("header", "footer")
    ]  # fmt: skip

    def resolve(url: str) -> str:
        if url.startswith(("#", "?", "//")) or ":" in url.split("/")[0]:
            return url if not url.startswith("#") else f"{origin}/{url}"
        path = "/" + url.lstrip("/")
        return origin + path + ("" if "." in path.rsplit("/", 1)[-1] or path.endswith("/") or "#" in path else "/")

    page = render_page(
        site, PageData("shop", "/shop-look", "Shop"), frame, library,
        theme_resolve=_font(settings, site_id, resolve), publish=PublishInfo(origin, "/shop-look"), resolve=resolve,
    )  # fmt: skip
    found = re.search(r'<body>\s*<a class="ps-skip"[^>]*>.*?</a>(.*?)<main id="main"[^>]*>.*?</main>(.*)</body>', page, re.S)  # fmt: skip
    css = re.search(r"<style>(.*?)</style>", page, re.S)
    icon = re.search(r'<link rel="icon" href="([^"]*)"', page)
    if found is None or css is None:
        return None
    scripts = re.compile(r"<script\b.*?</script>", re.S)
    index = next((c.path for c in site.collections if c.id == ID), "/shop")
    return {
        "css": css.group(1), "before": scripts.sub("", found.group(1)).strip(), "after": scripts.sub("", found.group(2)).strip(),
        "attrs": "", "icon": html.unescape(icon.group(1)) if icon else "", "home": f"{origin}{index}/",
    }  # fmt: skip


def send_look(settings: Settings, site_id: str, core: Library) -> bool:
    """Tell Shop about this site: its address, its design, and where to say that something changed."""
    from .sites import site_db

    with site_db(settings, site_id) as conn:
        link = integrations.link(conn, ID)
        name = conn.execute("SELECT name FROM site").fetchone()["name"]
    if not link.get("url") or not link.get("key"):
        return False
    drawn = look(settings, site_id, core)
    if drawn is None:
        return False
    origin = "/".join(drawn["home"].split("/")[:3])
    answer = _json("PUT", link, "/api/v1/sites", {"url": origin, "name": name, "look": drawn, "hook_url": f"{origin}/_ps/shop"})  # fmt: skip
    with site_db(settings, site_id) as conn, transaction(conn):
        change(conn, secret=str(answer.get("secret") or ""), joined=origin)
    return True


# --------------------------------------------------------------------------- published sites


def before_publish(settings: Settings, site_id: str) -> str:
    """Today's products go out with a publish. If Shop can't be reached, the last ones do."""
    try:
        sync(settings, site_id)
    except AppError as exc:
        return f"The products are as they were last time: {exc.message}"
    return ""


def after_publish(settings: Settings, site_id: str, core: Library, held: dict[str, Any]) -> str:
    """Keep what was just published, to build from when only the products change; and send Shop the
    look, if there's a shop."""
    from .sites import site_db

    with site_db(settings, site_id) as conn:
        connected = bool(integrations.link(conn, ID).get("url"))
        folder = site_folder(settings, site_id)
        if not connected:
            for name in ("published.db", "published.json"):
                (folder / name).unlink(missing_ok=True)
            return ""
        partial = folder / ".published.db.tmp"
        partial.unlink(missing_ok=True)
        with contextlib.closing(sqlite3.connect(partial)) as target:
            conn.backup(target)
    partial.replace(folder / "published.db")
    (folder / "published.json").write_text(json.dumps(held), encoding="utf-8")
    try:
        send_look(settings, site_id, core)
    except AppError as exc:
        return f"Shop's cart and checkout still have the site's last design: {exc.message}"
    return ""


def rebuild(settings: Settings, site_id: str, core: Library) -> bool:
    """Publish the products again and nothing else: everything but them is as it was last published."""
    from .publish import build
    from .sites import use_database

    folder = site_folder(settings, site_id)
    kept = folder / "published.db"
    if not kept.is_file():
        return False
    try:
        held = json.loads((folder / "published.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        held = {}
    with use_database(site_id, kept):
        build(settings, site_id, core, held)
    return True


def refresh(settings: Settings, site_id: str, core: Library) -> bool:
    """Something may have changed in Shop: see, and publish it if so."""
    if not sync(settings, site_id):
        return False
    rebuild(settings, site_id, core)
    log.info("Products changed in Shop: published %s again", site_id)
    return True


def refresh_due(settings: Settings, core: Library) -> None:
    """The hourly look, for every connected site here."""
    from .sites import list_sites, site_db

    for site in list_sites(settings):
        try:
            with site_db(settings, site["id"]) as conn:
                if not integrations.link(conn, ID).get("url"):
                    continue
            at = copy_of(settings, site["id"]).get("at")
            if at and datetime.now(UTC) - datetime.fromisoformat(str(at).replace("Z", "+00:00")) < timedelta(seconds=CHECK_SECONDS):  # fmt: skip
                continue
            refresh(settings, site["id"], core)
        except AppError as exc:
            log.info("Couldn't bring %s's products up to date: %s", site["id"], exc.message)
        except Exception:
            log.exception("Couldn't bring %s's products up to date", site["id"])


def keep_fresh(settings: Settings, core: Library, stop: threading.Event | None = None) -> None:
    """Behind StudioHub: every account's sites, all the time the app runs."""
    stop = stop or threading.Event()
    while not stop.wait(300):
        root = settings.hub_root
        for folder in sorted(root.glob("*/pages/pages.db")) if root else []:
            try:
                refresh_due(replace(settings, data_dir=folder.parent), core)
            except Exception:
                log.exception("Couldn't look at %s's shops", folder.parent.parent.name)


# --------------------------------------------------------------------------- hearing from Shop


def heard(settings: Settings, site_id: str, core: Library, body: bytes, signature: str) -> int:
    """Shop's message that a product changed (`/_ps/shop`). The answer's status; the work is done
    after it's been given."""
    from .sites import NotFound, site_db

    try:
        with site_db(settings, site_id) as conn:
            secret = str(own(_settings(conn)).get("secret") or "")
    except (NotFound, sqlite3.Error):
        return 404
    parts = dict(p.split("=", 1) for p in signature.split(",") if "=" in p)
    stamp = parts.get("t", "")
    if not secret or not stamp.isdigit() or abs(time.time() - int(stamp)) > 600:
        return 403
    right = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(right, parts.get("v1", "")):
        return 403

    def work() -> None:
        try:
            refresh(settings, site_id, core)
        except AppError as exc:
            log.info("Couldn't bring %s's products up to date: %s", site_id, exc.message)
        except Exception:
            log.exception("Couldn't bring %s's products up to date", site_id)

    in_background(work)
    return 202


def in_background(work: Callable[[], None]) -> None:
    """Tests replace this to do it at once."""
    threading.Thread(target=work, name="shop", daemon=True).start()


def save_cart(settings: Settings, site_id: str, shown: bool) -> dict[str, Any]:
    from .sites import site_db

    with site_db(settings, site_id) as conn, transaction(conn):
        if not integrations.link(conn, ID).get("url"):
            raise Conflict("Connect Shop first.")
        change(conn, cart=shown)
    return view(settings, site_id)
