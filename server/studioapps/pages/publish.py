"""Publishing: the site as plain files, ready for any web server.

Output goes to the site's `public/` folder:

    index.html, features/index.html, …        every published page (drafts and item pages left out)
    blog/my-post/index.html, …                every visible collection item
    blog/feed.xml                             feeds (when the site's address is set)
    assets/…, media/…                         the template's files and the media library
    dl/<item>/index.html                      download links; the edge counts them on the way (0.8)
    404.html, robots.txt, sitemap.xml

Every address inside the pages is relative, so the folder works at a domain's root or in a
sub-folder. Each publish renders everything (it's quick), but only writes files whose content
changed and removes files nothing produces any more, so a sync or a CDN sees only real changes.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import sqlite3
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import hooks, redirects, shop, versions
from .config import Settings
from .db import now, site_folder, transaction
from .editing import Conflict
from .fonts import unused_font_file
from .ids import new_id
from .render.components import Library
from .render.fields import safe_url
from .render.items import CollectionData, rss, visible
from .render.page import PageData, PublishInfo, SectionData, SiteData, relative_resolver, render_page
from .render.posts import archive_base, archive_pages, index_json
from .render.scripts import ps_file, ps_files
from .render.search import SEARCH_MARK
from .render.search import entry as search_entry
from .render.search import index_json as search_json
from .sites import assets_dir, load_sections, load_site, media_dir, site_db
from .templates import site_library

ANALYTICS = {"none", "goatcounter", "plausible", "umami"}
_HTTPS = re.compile(r"^https://[A-Za-z0-9.-]+(?::\d{1,5})?(?:/[A-Za-z0-9._~/-]*)?$")
_ORIGIN = re.compile(r"^https?://[A-Za-z0-9.-]+(?::\d{1,5})?$")
_DOMAIN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")
_SITE_PATH = re.compile(r"^/[A-Za-z0-9._~/-]*(?:#[A-Za-z0-9_-]+)?$")
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
MANIFEST = ".pages-manifest.json"


# --------------------------------------------------------------------------- settings


def normalise_settings(value: Any) -> dict[str, Any]:
    """The site's publishing settings: its address, a share image, and analytics."""
    if not isinstance(value, dict):
        raise Conflict("Settings must be an object.")
    url = str(value.get("url") or "").strip().rstrip("/")
    if url and not _ORIGIN.match(url):
        raise Conflict("The site's address looks like https://example.com (no path).")
    share = safe_url(value.get("shareImage")) if value.get("shareImage") else ""
    raw_analytics = value.get("analytics")
    analytics_in: dict[str, Any] = raw_analytics if isinstance(raw_analytics, dict) else {}
    provider = str(analytics_in.get("provider") or "none")
    if provider not in ANALYTICS:
        raise Conflict("Analytics is none, GoatCounter, Plausible or Umami.")
    analytics: dict[str, str] = {"provider": provider}
    if provider == "goatcounter":
        endpoint = str(analytics_in.get("endpoint") or "").strip()
        if not _HTTPS.match(endpoint):
            raise Conflict("GoatCounter needs its address, like https://stats.example.com/count.")
        analytics["endpoint"] = endpoint if endpoint.endswith("/count") else endpoint.rstrip("/") + "/count"
    elif provider == "plausible":
        domain = str(analytics_in.get("domain") or "").strip().lower()
        script = str(analytics_in.get("script") or "https://plausible.io/js/script.js").strip()
        if not _DOMAIN.match(domain) or not _HTTPS.match(script):
            raise Conflict("Plausible needs the site's domain (example.com) and its script address.")
        analytics |= {"domain": domain, "script": script}
    elif provider == "umami":
        script = str(analytics_in.get("script") or "").strip()
        website = str(analytics_in.get("website") or "").strip().lower()
        if not _HTTPS.match(script) or not _UUID.match(website):
            raise Conflict("Umami needs its script address and the website id it gave you.")
        analytics |= {"script": script, "website": website}
    raw_visitors = value.get("visitors")
    visitors_in: dict[str, Any] = raw_visitors if isinstance(raw_visitors, dict) else {}
    privacy = str(visitors_in.get("privacy") or "").strip()
    if privacy and not (_SITE_PATH.match(privacy) or _HTTPS.match(privacy)):
        raise Conflict("The privacy page is one of the site's pages (/privacy/) or a full https:// address.")
    visitors = {"detailed": bool(visitors_in.get("detailed")), "privacy": privacy}
    return {"url": url, "shareImage": share, "analytics": analytics, "visitors": visitors}


def analytics_snippet(settings_json: dict[str, Any]) -> str:
    """The site's analytics tag, and the cookie question when detailed visits are on (tracking.py)."""
    v = settings_json.get("visitors") or {}
    if not v.get("detailed"):
        return _provider_snippet(settings_json)
    tag = f'<script defer src="/_ps/visits.js" data-privacy="{html.escape(v.get("privacy") or "")}"></script>'
    return "\n".join(part for part in (_provider_snippet(settings_json), tag) if part)


def _provider_snippet(settings_json: dict[str, Any]) -> str:
    a = settings_json.get("analytics") or {}
    esc = html.escape
    if a.get("provider") == "goatcounter":
        endpoint = a["endpoint"]
        script = endpoint.rsplit("/", 1)[0] + "/count.js"
        return f'<script data-goatcounter="{esc(endpoint)}" async src="{esc(script)}"></script>'
    if a.get("provider") == "plausible":
        return f'<script defer data-domain="{esc(a["domain"])}" src="{esc(a["script"])}"></script>'
    if a.get("provider") == "umami":
        return f'<script defer src="{esc(a["script"])}" data-website-id="{esc(a["website"])}"></script>'
    return ""


def read_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    raw = json.loads(conn.execute("SELECT settings FROM site").fetchone()["settings"] or "{}")
    publishing = raw.get("publishing") or {}
    return {"url": publishing.get("url", ""), "shareImage": publishing.get("shareImage", ""),
            "analytics": publishing.get("analytics") or {"provider": "none"},
            "visitors": publishing.get("visitors") or {"detailed": False, "privacy": ""}}  # fmt: skip


def save_settings(conn: sqlite3.Connection, value: Any) -> dict[str, Any]:
    clean = normalise_settings(value)
    with transaction(conn):
        raw = json.loads(conn.execute("SELECT settings FROM site").fetchone()["settings"] or "{}")
        raw["publishing"] = clean
        conn.execute("UPDATE site SET settings = ?, updated_at = ?", (json.dumps(raw), now()))
    return clean


# --------------------------------------------------------------------------- building


@dataclass(slots=True)
class Report:
    pages: int = 0
    items: int = 0
    written: int = 0
    unchanged: int = 0
    removed: int = 0
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"pages": self.pages, "items": self.items, "written": self.written, "unchanged": self.unchanged,
                "removed": self.removed, "warnings": self.warnings}  # fmt: skip


def public_dir(settings: Settings, site_id: str) -> Path:
    return site_folder(settings, site_id) / "public"


class _Writer:
    """Writes files only when their content changed, and remembers what it wrote."""

    def __init__(self, root: Path, report: Report) -> None:
        self.root = root
        self.report = report
        self.produced: set[str] = set()
        self.scripts: set[str] = set()  # _ps/ files the pages refer to (libraries, section scripts)

    def text(self, rel: str, content: str) -> None:
        if rel.endswith(".html"):
            self.scripts.update(ps_files(content))
        self.bytes(rel, content.encode())

    def bytes(self, rel: str, data: bytes) -> None:
        self.produced.add(rel)
        target = self.root / rel
        if target.is_file() and _same(target, data):
            self.report.unchanged += 1
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(f".{target.name}.tmp")
        temp.write_bytes(data)
        temp.replace(target)  # atomic: a visitor never gets half a file
        self.report.written += 1

    def copy(self, rel: str, source: Path) -> None:
        self.produced.add(rel)
        target = self.root / rel
        if target.is_file() and target.stat().st_size == source.stat().st_size and _same(target, source.read_bytes()):
            self.report.unchanged += 1
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        self.report.written += 1

    def remove_stale(self) -> None:
        for path in sorted(self.root.rglob("*"), reverse=True):
            rel = path.relative_to(self.root).as_posix()
            if path.is_file() and rel not in self.produced and rel != MANIFEST:
                path.unlink()
                self.report.removed += 1
            elif path.is_dir() and not any(path.iterdir()):
                path.rmdir()


def _same(path: Path, data: bytes) -> bool:
    return hashlib.sha256(path.read_bytes()).digest() == hashlib.sha256(data).digest()


def _page_file(path: str) -> str:
    clean = path.strip("/")
    return f"{clean}/index.html" if clean else "index.html"


_STUB = (
    '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>Moved</title>\n'
    '<meta name="robots" content="noindex">\n{canonical}<meta http-equiv="refresh" content="0; url={href}">\n'
    '</head>\n<body>\n<p>This page has moved to <a href="{href}">{label}</a>.</p>\n</body>\n</html>\n'
)


def _write_redirects(settings: Settings, site_id: str, writer: _Writer, origin: str, taken: set[str]) -> None:
    """The site's redirects, for every kind of host (see redirects.py)."""
    with site_db(settings, site_id) as conn:
        found = redirects.table(conn, taken)
    if not found:
        return
    writer.text("_ps/redirects.json", json.dumps(found, sort_keys=True, ensure_ascii=False, indent=1))
    lines = [
        f"{old} {new if new.startswith('http') else new.rstrip('/') + '/'} 301" for old, new in sorted(found.items())
    ]
    writer.text("_redirects", "\n".join(lines) + "\n")
    for old, new in sorted(found.items()):
        if "." in old.rsplit("/", 1)[-1]:
            continue  # an old file's address (/about.php): the redirect files cover it
        external = new.startswith(("http://", "https://"))
        href = new if external else relative_resolver(old)(new)
        canonical = new if external else (origin + (new.rstrip("/") + "/") if origin else "")
        writer.text(
            _page_file(old),
            _STUB.format(
                href=html.escape(href, quote=True), label=html.escape(new),
                canonical=f'<link rel="canonical" href="{html.escape(canonical, quote=True)}">\n' if canonical else "",
            ),
        )  # fmt: skip


def _not_found_page(site: SiteData, library: Library, sections_of: Any) -> tuple[PageData, list[SectionData]]:
    """The site's own /404 page if it has one; otherwise one built from the home page's frame."""
    own = next((p for p in site.pages if p.slug == "/404"), None)
    if own:
        return own, sections_of(own.id)
    home = next((p for p in site.pages if p.slug == "/"), None)
    frame = sections_of(home.id) if home else []
    top = [s for s in frame if (c := library.get(s.component_id)) and c.placement == "header"]
    bottom = [s for s in frame if (c := library.get(s.component_id)) and c.placement == "footer"]
    middle = [
        SectionData(
            "nf1", "core/page-header", {"heading": "Page not found", "text": "There's nothing at this address."}
        ),
        SectionData(
            "nf2",
            "core/buttons",
            {"align": "left", "buttons": [{"label": "Go to the home page", "link": "/", "style": "primary"}]},
        ),
    ]
    return PageData("404", "/404", "Page not found", {"noindex": True}), [*top, *middle, *bottom]


def _live(site: SiteData, held: dict[str, dict[str, dict[str, Any]]], cache: dict[str, list[SectionData]]) -> None:
    """Pages and items holding back their changes, as their live versions."""
    from .visual import to_sections

    for n, page in enumerate(site.pages):
        content = held.get("page", {}).get(page.id)
        if content is None:
            continue
        site.pages[n] = replace(
            page, title=str(content.get("title") or page.title), slug=str(content.get("slug") or page.slug),
            seo=content.get("seo") or {}, blog=content.get("blog") or {}, status=str(content.get("status") or "draft"),
        )  # fmt: skip
        if content.get("design"):
            cache[page.id] = to_sections(content["design"])
        else:
            cache[page.id] = [
                SectionData(str(s.get("id")), str(s.get("component")), s.get("values") or {}, s.get("variant"))
                for s in content.get("sections") or []
            ]
    for collection in site.collections:
        for n, item in enumerate(collection.items):
            content = held.get("item", {}).get(item.id)
            if content is not None:
                collection.items[n] = replace(
                    item, slug=str(content.get("slug") or item.slug), values=content.get("values") or {},
                    status=str(content.get("status") or "draft"), published_at=content.get("published_at"),
                )  # fmt: skip


def build(
    settings: Settings, site_id: str, core: Library, held: dict[str, dict[str, dict[str, Any]]] | None = None
) -> Report:
    report = Report()
    site = load_site(settings, site_id)
    with site_db(settings, site_id) as conn:
        library = site_library(conn, core)
        publishing = read_settings(conn)
    origin = publishing["url"]
    analytics = analytics_snippet(publishing)
    if not origin:
        report.warnings.append("Set the site's address in Settings → Site to get a sitemap, feeds and share links.")

    out = public_dir(settings, site_id)
    out.mkdir(parents=True, exist_ok=True)
    writer = _Writer(out, report)
    sections_cache: dict[str, list[SectionData]] = {}
    _live(site, held or {}, sections_cache)

    def sections_of(page_id: str) -> list[SectionData]:
        if page_id not in sections_cache:
            sections_cache[page_id] = load_sections(settings, site_id, page_id)
        return sections_cache[page_id]

    def info(path: str) -> PublishInfo:
        return PublishInfo(origin=origin, path=path, analytics=analytics, share_image=publishing["shareImage"])

    addresses: list[tuple[str, str | None]] = []  # for the sitemap: (path, last modified)
    search_index: list[dict[str, str]] = []  # every page and post that can be found, for search sections
    searching = False  # whether any page has a Search section

    for page in site.pages:
        if page.item_template or page.status != "published" or page.slug == "/404":
            continue
        page_html = render_page(site, page, sections_of(page.id), library, publish=info(page.slug))
        writer.text(_page_file(page.slug), page_html)
        report.pages += 1
        searching = searching or SEARCH_MARK in page_html
        if not page.seo.get("noindex"):
            addresses.append((page.slug, None))
            if hit := search_entry(page.slug, page_html):
                search_index.append(hit)

    # Category and tag pages: a blog page showing only those posts.
    for path, page, archive in archive_pages(site):
        writer.text(
            _page_file(path),
            render_page(site, page, sections_of(page.id), library, publish=info(path), archive=archive),
        )
        report.pages += 1
        if not page.seo.get("noindex"):
            addresses.append((path, None))

    for collection in site.collections:
        item_page = next((p for p in site.pages if p.id == collection.item_page), None)
        if item_page is None:
            report.warnings.append(f"{collection.name} has no item page, so its items weren't published.")
            continue
        for item in visible(collection):
            path = collection.item_url(item)
            html_text = render_page(site, item_page, sections_of(item_page.id), library, item=item, publish=info(path))
            writer.text(_page_file(path), html_text)
            report.items += 1
            addresses.append((path, str(item.values.get("updated") or "") or item.published_at))
            searching = searching or SEARCH_MARK in html_text
            if hit := search_entry(path, html_text):
                search_index.append(hit)
            _download_stub(writer, collection, item)
        # Every post's short fields, for lists that page in the browser (posts.js).
        writer.text(
            f"_ps/posts/{collection.id}.json",
            index_json(collection, site.media, archive_base(site.pages, collection.id)),
        )
        if collection.feed and origin:
            name = str(site.globals.get("siteName") or site.name)
            feed = rss(
                name, str(site.globals.get("description") or ""), collection, origin, _absolute(origin), site.media
            )
            writer.text(f"{collection.path.strip('/')}/feed.xml", feed)

    if searching:
        writer.text("_ps/search.json", search_json(search_index))

    # Every address a page was written at (a redirect from one of them is left out: the page wins).
    pages_written = {"/" + rel[: -len("/index.html")] if rel != "index.html" else "/" for rel in writer.produced
                     if rel.endswith("index.html")}  # fmt: skip
    _write_redirects(settings, site_id, writer, origin, pages_written)

    nf_page, nf_sections = _not_found_page(site, library, sections_of)
    # 404.html is served for any missing address, so its links are absolute from the site's root.
    writer.text("404.html", render_page(site, nf_page, nf_sections, library, base="",
                                        publish=PublishInfo(origin, "/", analytics, publishing["shareImage"]))
                .replace('href="./', 'href="/').replace('src="./', 'src="/').replace('url("./', 'url("/'))  # fmt: skip

    for folder, prefix in ((assets_dir(settings, site_id), "assets"), (media_dir(settings, site_id), "media")):
        for file in sorted(folder.rglob("*")) if folder.is_dir() else []:
            rel = file.relative_to(folder).as_posix()
            if prefix == "assets" and unused_font_file(site.theme, rel):
                continue  # a font picked and changed again before saving
            if file.is_file() and not file.name.startswith("."):
                writer.copy(f"{prefix}/{file.relative_to(folder).as_posix()}", file)

    sitemap_line = ""
    if origin:
        entries = "".join(
            f"<url><loc>{html.escape(origin + (p if p.endswith('/') else p + '/'))}</loc>"
            + (f"<lastmod>{d[:10]}</lastmod>" if d else "")
            + "</url>"
            for p, d in addresses
        )
        writer.text(
            "sitemap.xml",
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + entries.replace(f"{origin}//", f"{origin}/")
            + "</urlset>\n",
        )
        sitemap_line = f"\nSitemap: {origin}/sitemap.xml"
    writer.text("robots.txt", f"User-agent: *\nAllow: /{sitemap_line}\n")

    # The known libraries and section scripts the pages use, served from the site itself.
    for rel in sorted(writer.scripts):
        found = ps_file(rel, library)
        if found is not None:
            writer.bytes(f"_ps/{rel}", found[0])

    writer.remove_stale()
    (out / MANIFEST).write_text(json.dumps(sorted(writer.produced)), encoding="utf-8")
    return report


def _absolute(origin: str) -> Any:
    def resolve(url: str) -> str:
        if url.startswith(("http://", "https://")):
            return url
        return f"{origin}/{url.lstrip('/')}" + ("" if "." in url.rsplit("/", 1)[-1] or url.endswith("/") else "/")

    return resolve


def _download_stub(writer: _Writer, collection: CollectionData, item: Any) -> None:
    """dl/<item>/index.html: sends the visitor on to the file. On a server with the edge in front,
    the edge counts the download first (0.8); without it, the file still downloads."""
    file_field = next((f["key"] for f in collection.fields if f["type"] == "file"), None)
    path = str(item.values.get(file_field) or "") if file_field else ""
    if not path.startswith("media/files/"):
        return
    target = "../../" + path
    writer.text(
        f"dl/{item.id}/index.html",
        f'<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex">'
        f'<meta http-equiv="refresh" content="0; url={html.escape(target)}">'
        f'<title>Downloading…</title><p><a href="{html.escape(target)}">Download the file</a></p>',
    )


# --------------------------------------------------------------------------- history


def record(conn: sqlite3.Connection, user: str, report: Report, started: str) -> dict[str, Any]:
    entry = {"id": new_id("pub", 10), "started_at": started, "finished_at": now(), "by": user} | report.as_dict()
    with transaction(conn):
        raw = json.loads(conn.execute("SELECT settings FROM site").fetchone()["settings"] or "{}")
        raw["publishHistory"] = [entry, *(raw.get("publishHistory") or [])][:20]
        conn.execute("UPDATE site SET settings = ?", (json.dumps(raw),))
    return entry


def history(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    raw = json.loads(conn.execute("SELECT settings FROM site").fetchone()["settings"] or "{}")
    return list(raw.get("publishHistory") or [])


def publish(
    settings: Settings, site_id: str, core: Library, user: str, selection: versions.Selection | None = None
) -> dict[str, Any]:
    """Publish the site. Pages and items the selection leaves out (by default, those holding back
    their changes) go out as their live version; everything else as it is now, and becomes live."""
    started = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    problems = [shop.before_publish(settings, site_id)]
    with site_db(settings, site_id) as conn:
        held = versions.held_back(conn, selection or versions.Selection())
    report = build(settings, site_id, core, held)
    problems.append(shop.after_publish(settings, site_id, core, held))
    report.warnings += [p for p in problems if p]
    with site_db(settings, site_id) as conn:
        entry = record(conn, user, report, started)
        with transaction(conn):
            versions.mark_published(conn, held, user)
        entry["heldBack"] = sum(len(v) for v in held.values())
        _tell_hooks(settings, conn, site_id, entry)
        hooks.tell_hub(conn, "site.published", f"published-{site_id}-{started}",
                       {"pages": entry.get("pages"), "items": entry.get("items")}, link=f"/pages/{site_id}")  # fmt: skip
        return entry


def _tell_hooks(settings: Settings, conn: sqlite3.Connection, site_id: str, entry: dict[str, Any]) -> None:
    """The site's `published` hooks: what went out, and a link to a zip of it (hooks.py)."""
    if not conn.execute("SELECT 1 FROM hooks WHERE event = 'published' AND active = 1").fetchone():
        return
    token = hooks.archive_link(public_dir(settings, site_id))
    app = settings.base_url.rstrip("/")
    if settings.base_path and not app.endswith(settings.base_path):
        app += settings.base_path
    address = read_settings(conn)["url"]
    hooks.fire(conn, "published", {
        "address": address, "pages": entry.get("pages"), "items": entry.get("items"),
        "archive": f"{app}/_ps/archive/{token}.zip", "archiveExpires": hooks.ARCHIVE_SECONDS,
    })  # fmt: skip
