"""A whole page: theme, sections and site-wide values rendered into one HTML document.

The same function serves the editor's preview and (from 0.6) the static publish, so what you see
while editing is exactly what visitors get.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import resources
from typing import Any
from urllib.parse import urlsplit

from .components import Component, Library
from .fields import prepare, safe_url
from .items import CollectionData, ItemData, groups, list_values, prepare_item, sample_item
from .placeholders import Markup, render
from .posts import Blog, archive_base, link_archives, paging, post_index
from .safety import clean_output, resolve_css_urls
from .scripts import page_scripts, script_key
from .theme import font_preloads, logo, mode_switch, motion, reveal, theme_css

_BASE_CSS = resources.files("studioapps.pages.render").joinpath("base.css").read_text(encoding="utf-8")

HTML_PIECE = "ps/html"
CSS_PIECE = "ps/css"
"""A visual page's pieces (see visual.py): its cleaned HTML between live blocks, and its CSS."""

_STORED_REF = re.compile(r'(\s(?:src|href|poster)=")((?:media|assets)/[^"]*)"')
_COMPONENT_CLASS = re.compile(r"\bps-c-([a-z0-9-]+)")


def resolve_refs(markup: str, resolve: Any) -> str:
    """Stored addresses (media/…, assets/…) in a visual page's HTML, pointed where the page is."""
    return _STORED_REF.sub(lambda m: f'{m.group(1)}{html.escape(resolve(html.unescape(m.group(2))))}"', markup)


_MISSING = (
    '<div class="ps-missing" role="note" style="padding:1rem;margin:1rem;border:1px dashed currentColor;'
    "border-radius:8px;font:14px system-ui\">This section uses {name}, which isn't installed.</div>"
)


@dataclass(slots=True)
class PageData:
    id: str
    slug: str
    title: str
    seo: dict[str, Any] = field(default_factory=dict)
    item_template: bool = False
    status: str = "published"
    blog: dict[str, Any] = field(default_factory=dict)
    """Blog settings (posts.Blog): a blog page shows a collection's posts."""


@dataclass(slots=True)
class SectionData:
    id: str
    component_id: str
    values: dict[str, Any] = field(default_factory=dict)
    variant: str | None = None


@dataclass(slots=True)
class SiteData:
    name: str
    theme: dict[str, Any]
    globals: dict[str, Any]
    pages: list[PageData]
    lang: str = "en"
    globals_schema: list[dict[str, Any]] = field(default_factory=list)
    media: dict[str, dict[str, Any]] = field(default_factory=dict)
    """Library images and files by path ("media/med_….webp"): sizes, smaller copies, alt text."""
    dark_images: dict[str, str] = field(default_factory=dict)
    """Images with a version for dark mode, by path or address, and that version's."""
    collections: list[CollectionData] = field(default_factory=list)
    apps: dict[str, dict[str, str]] = field(default_factory=dict)
    """Connected Studio apps' public addresses: {"forms": {"url": …}, "campaign": {"url", "account"}}."""
    fetch_origins: list[str] = field(default_factory=list)
    """Public APIs the site's scripts may reach directly (https origins)."""
    fetch: Callable[[str, str, str], Any] | None = None
    """(connection, path, query) → the API's JSON, for sections filled from an API (connections.py)."""

    shop: dict[str, str] = field(default_factory=dict)
    """A connected Shop's address, and its cart's when the menu shows one (shop.py)."""

    def collection(self, collection_id: str) -> CollectionData | None:
        return next((c for c in self.collections if c.id == collection_id), None)


def url_resolver(base: str) -> Any:
    """Point site addresses at `base` (the preview's /site prefix; empty when published)."""
    base = base.rstrip("/")

    def resolve(url: str) -> str:
        if url.startswith("/") and not url.startswith("//"):
            return base + url if base else url
        if ":" in url.split("/")[0] or url.startswith(("#", "?", "//")):
            return url
        return f"{base}/{url}"

    return resolve


def relative_resolver(current: str) -> Callable[[str], str]:
    """Addresses relative to the page at `current` ("/blog/my-post"), for publishing: the files then
    work wherever the site is served from, a domain's root or a folder. Pages are folders with an
    index.html, so "/features" becomes "../../features/" from /blog/my-post."""
    depth = len([part for part in current.strip("/").split("/") if part])
    prefix = "../" * depth or "./"

    def resolve(url: str) -> str:
        if url.startswith(("#", "?", "//")) or ":" in url.split("/")[0]:
            return url
        cut = min((i for i in (url.find("#"), url.find("?")) if i != -1), default=len(url))
        path, rest = url[:cut].lstrip("/"), url[cut:]
        if path and "." not in path.rsplit("/", 1)[-1] and not path.endswith("/"):
            path += "/"
        return prefix + path + rest

    return resolve


@dataclass(slots=True)
class PublishInfo:
    """What a published page adds: its full address, the site's analytics, a share image."""

    origin: str  # "https://example.com", or "" when the site's address isn't set
    path: str  # this page's address, like "/blog/my-post"
    analytics: str = ""  # the analytics snippet (already checked)
    share_image: str = ""  # a site-wide share image (media path), used when a page has none


def _nav(
    site: SiteData,
    current: PageData,
    resolve: Any,
    published_only: bool = False,
    values: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """The site's menu for a page. An entry with links under it is a drop-down: its own page, when it
    has one, comes first inside, since pressing it opens the drop-down."""
    pages = {p.id: p for p in site.pages}
    values = values if values is not None else site.globals

    def one(entry: Mapping[str, Any]) -> dict[str, Any] | None:
        label = str(fill_globals(str(entry.get("label") or ""), values))
        page = pages.get(str(entry.get("page") or ""))
        if page and published_only and page.status != "published":
            return None  # a menu link to a draft page would lead nowhere on the published site
        if page:
            return {"label": label, "href": resolve(page.slug), "current": page.id == current.id}
        link = safe_url(fill_globals(str(entry.get("link") or ""), values))
        return {"label": label, "href": resolve(link), "current": False} if link else None

    items = []
    for entry in site.globals.get("nav") or []:
        if not isinstance(entry, Mapping):
            continue
        own = one(entry)
        style = str(entry.get("style") or "")
        under = [s for sub in entry.get("items") or [] if isinstance(sub, Mapping) and (s := one(sub))]
        if under:
            inside = [own, *under] if own else under
            label = str(fill_globals(str(entry.get("label") or ""), values))
            current_here = any(s["current"] for s in inside)
            items.append({"label": label, "href": "", "current": current_here, "style": style, "items": inside})
        elif own:
            items.append({**own, "style": style, "items": []})
    return items


def _flat(nav: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The menu without drop-downs, for footers: every link is simply there."""
    return [link for n in nav for link in ([{"style": "", **s, "items": []} for s in n["items"]] or [n])]


_GLOBAL_TOKEN = re.compile(r"\{\{\s*globals\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def fill_globals(value: Any, globals_: Mapping[str, Any]) -> Any:
    """Let people write {{globals.hostedLimit}} inside their own text: each token becomes that
    site value, as plain text. Nothing else in a field is ever treated as a template."""

    def text_of(key: str) -> str:
        v = globals_.get(key)
        if isinstance(v, bool):
            return "yes" if v else "no"
        if isinstance(v, int | float | str) and not isinstance(v, Markup):
            return str(v)
        return ""

    if isinstance(value, Markup):
        return Markup(_GLOBAL_TOKEN.sub(lambda m: html.escape(text_of(m.group(1))), value))
    if isinstance(value, str):
        return _GLOBAL_TOKEN.sub(lambda m: text_of(m.group(1)), value)
    if isinstance(value, list):
        return [fill_globals(v, globals_) for v in value]
    if isinstance(value, dict):
        return {k: fill_globals(v, globals_) for k, v in value.items()}
    return value


def render_section(component: Component, section: SectionData, shared: Mapping[str, Any], resolve: Any) -> str:
    # Site values are filled in before the fields are checked, so a link like
    # "{{globals.appUrl}}/signup" is judged (and pointed) as the address it becomes.
    globals_ = shared.get("globals") or {}
    variation = component.variation(section.variant)
    fields = component.fields_for(section.variant)
    values = fill_globals(prepare(fields, fill_globals(section.values, globals_), resolve), globals_)
    site: SiteData | None = shared.get("_site")
    blog = Blog.of(shared.get("_blog"))
    archive: dict[str, str] = shared.get("_archive") or {}
    for f in fields:
        if f["type"] != "collection":
            continue
        # A list with no collection of its own shows its blog page's posts (and, on a category or
        # tag page, only those), unless it filters them itself.
        chosen = str(section.values.get(f["key"]) or "") or blog.collection
        collection = site.collection(chosen) if site else None
        if collection is None:
            values[f["key"]], values[f"{f['key']}Groups"], values[f"{f['key']}Name"] = [], [], ""
            continue
        own_filter = bool(
            str(section.values.get("category") or "").strip() or str(section.values.get("tag") or "").strip()
        )
        category = str(section.values.get("category") or "").strip()
        tag = str(section.values.get("tag") or "").strip()
        if not own_filter and chosen == blog.collection:
            category, tag = archive.get("category") or blog.category, archive.get("tag") or blog.tag
            if archive.get("name") and not archive.get("headed"):
                # On a category or tag page, the first list showing it is headed by its name.
                values["archiveName"] = values["heading"] = archive["name"]
                values["intro"] = ""
                archive["headed"] = "yes"
        media = site.media if site else {}
        archives = archive_base(site.pages, collection.id, drafts=bool(shared.get("preview"))) if site else None
        paged = any(x["key"] == "perPage" for x in fields)
        filters = {**section.values, "category": category, "tag": tag}
        if paged:
            filters["limit"] = 0
        items = [
            link_archives(item, archives, resolve)
            for item in fill_globals(list_values(collection, filters, resolve, media), shared["globals"])
        ]
        if paged:
            try:
                per_page = max(0, int(section.values.get("perPage") or 0))
            except (TypeError, ValueError):
                per_page = 0
            # "Numbered", "Previous and next" or "No page links" (the field's choices).
            picked = str(values.get("pager") or "").casefold()
            mode = {"previous and next": "prev-next", "no page links": "none"}.get(picked, "numbers")
            values["pager"], values[f"{f['key']}Paging"] = paging(
                collection=collection, template=variation.html, key=f["key"], total=len(items),
                per_page=per_page, mode=mode, category=category, tag=tag, outer=values,
                version=post_index(collection, media, archives)["version"],
            )  # fmt: skip
            if per_page:
                items = items[:per_page]
        values[f["key"]] = items
        values[f"{f['key']}Groups"] = groups(items)
        values[f"{f['key']}Name"] = collection.name
        values[f"{f['key']}Feed"] = resolve(collection.path + "/feed.xml") if collection.feed else ""
    for f in fields:
        if f["type"] == "products":
            values[f["key"]] = _products(site, f, section.values, shared, resolve)
    for f in fields:
        if f["type"] == "api":
            values[f["key"]], values[f"{f['key']}Error"] = api_items(
                values.get(f["key"]), site, shared.get("globals") or {}
            )
    for f in fields:
        if f["type"] == "studioRef":
            chosen = values.get(f["key"])
            ref: Mapping[str, str] = chosen if isinstance(chosen, Mapping) else {}
            values[f["key"]] = studio_ref(f["app"], ref, site.apps if site else {})
    context = {k: v for k, v in shared.items() if not k.startswith("_")}
    if component.placement == "footer" and isinstance(context.get("nav"), list):
        context |= {"nav": _flat(context["nav"]), "navLong": False, "shopCart": ""}
    values.setdefault("sectionId", section.id)  # for forms and anchors (#sent-<section>)
    inner = render(variation.html, {**context, **values})
    if component.source not in ("core", "pack"):  # packs were cleaned when they were installed
        # Only the app marks sections to run scripts; a template's HTML can't ask for one.
        inner = _SCRIPT_MARK.sub("", clean_output(inner))
    # The default variation gets its class only when it has styles of its own, so sections from
    # before 0.12 keep exactly the markup they had.
    named = variation is not component.default or bool(variation.css.strip())
    classes = f"ps-section {component.css_class}" + (f" ps-v-{variation.id}" if named else "")
    sid = html.escape(section.id)
    needs = variation.script or variation.requires
    run = f' data-ps-script="{html.escape(script_key(component.id, variation.id))}"' if needs else ""
    return f'<div class="{classes}" id="s-{sid}" data-ps-section="{sid}"{run}>{inner}</div>'


def _products(
    site: SiteData | None, f: Mapping[str, Any], stored: Mapping[str, Any], shared: Mapping[str, Any], resolve: Any
) -> list[dict[str, Any]]:
    """The products a section shows: the ones chosen, in that order; or everything on sale, perhaps of
    one category and up to a limit. A section for one product, on the Product page, shows that page's."""
    shop = site.collection("shop") if site else None
    if shop is None or site is None:
        return []
    one = f.get("max") == 1
    raw = stored.get(f["key"])
    chosen = [str(x) for x in raw] if isinstance(raw, list) else []
    if one and not chosen:
        item = shared.get("item")
        if isinstance(item, Mapping) and "buyUrl" in item:
            return [dict(item)]
    if chosen:
        by_id = {i.id: i for i in shop.items}
        return [prepare_item(shop, by_id[c], resolve, site.media) for c in chosen if c in by_id][: 1 if one else None]
    filters = {"category": stored.get("category"), "limit": 1 if one else stored.get("limit")}
    return list_values(shop, filters, resolve, site.media)


_TEMPLATE = re.compile(r"\{([A-Za-z0-9_.@-]{1,80})\}")


def _dig(data: Any, path: str) -> Any:
    """`releases.0.name` in parsed JSON ("" or "." is the whole answer)."""
    for part in [p for p in path.split(".") if p]:
        if isinstance(data, list) and part.isdigit() and int(part) < len(data):
            data = data[int(part)]
        elif isinstance(data, Mapping):
            data = data.get(part)
        else:
            return None
    return data


def _fill(template: str, item: Any) -> str:
    """ "{name} at {degree}°" with the item's values (numbers to two places at most)."""

    def one(m: re.Match[str]) -> str:
        value = item if m.group(1) == "@" else _dig(item, m.group(1))
        if isinstance(value, bool):
            return "yes" if value else "no"
        if isinstance(value, float):
            return f"{value:.2f}".rstrip("0").rstrip(".")
        return "" if value is None or isinstance(value, Mapping | list) else str(value)

    return _TEMPLATE.sub(one, template).strip()


def api_items(spec: Any, site: SiteData | None, globals_: Mapping[str, Any]) -> tuple[list[dict[str, str]], str]:
    """A section's list from one of the site's connections (an `api` field): `(items, problem)`.
    The site fetches it (cached per connection) when the page is drawn or published."""
    spec = spec if isinstance(spec, Mapping) else {}
    name = str(spec.get("connection") or "")
    if not name:
        return [], "Choose a connection (Settings → Connections) and what to ask it."
    if site is None or site.fetch is None:
        return [], "Lists from APIs can't be drawn here."
    today = datetime.now(UTC).date().isoformat()
    query = str(fill_globals(str(spec.get("query") or ""), dict(globals_))).replace("{today}", today)
    path = str(spec.get("path") or "/").replace("{today}", today)
    try:
        answer = site.fetch(name, path, query.lstrip("?"))
    except Exception as exc:
        return [], f"{name}: {getattr(exc, 'message', exc)}"
    found = _dig(answer, str(spec.get("items") or ""))
    rows = found if isinstance(found, list) else [found] if isinstance(found, Mapping) else []
    if not rows:
        return [], f"{name} answered, but there's no list at “{spec.get('items') or '(the whole answer)'}”."
    limit = int(str(spec.get("limit") or "12")) if str(spec.get("limit") or "12").isdigit() else 12
    items = []
    for row in rows[:limit]:
        link = safe_url(_fill(str(spec.get("link") or ""), row))
        image = safe_url(_fill(str(spec.get("image") or ""), row), allow_relative=False)
        items.append({
            "title": _fill(str(spec.get("title") or ""), row), "text": _fill(str(spec.get("text") or ""), row),
            "meta": _fill(str(spec.get("meta") or ""), row), "link": link, "image": image,
        })  # fmt: skip
    return items, ""


_REF = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_SCRIPT_MARK = re.compile(r'\sdata-ps-script="[^"]*"')


def studio_ref(app: str, picked: Mapping[str, str], apps: Mapping[str, Mapping[str, str]]) -> dict[str, str] | str:
    """A form or list picked in another Studio app → the public addresses a page needs, or "" when
    the app isn't connected or nothing usable was picked (the section then shows nothing)."""
    link = apps.get(app)
    if not link:
        return ""
    base = link["url"].rstrip("/")
    if app == "forms":
        slug = picked.get("slug", "")
        if not _REF.match(slug):
            return ""
        origin = "/".join(base.split("/")[:3])
        page = f"{base}/f/{slug}"
        return {"url": f"{page}?embed=1", "page": page, "origin": origin, "title": picked.get("title") or "Form"}
    if app == "campaign":
        list_id, account = picked.get("id", ""), link.get("account", "")
        if not _REF.match(list_id):
            return ""
        prefix = f"/a/{account}" if _REF.match(account) else ""
        return {"action": f"{base}{prefix}/f/{list_id}", "name": picked.get("name") or ""}
    return ""


# Forms' embedded page tells its frame how tall the form is, so there's never an inner
# scrollbar; after sending, the top of the form is brought back into view. Only messages from the
# frame itself, from Forms' own origin, are listened to.
_FRAME_SCRIPT = (
    "<script>addEventListener('message',function(e){var d=e.data||{};"
    "document.querySelectorAll('iframe[data-ps-frame]').forEach(function(f){"
    "if(f.contentWindow!==e.source||e.origin!==f.dataset.psFrame)return;"
    "if(typeof d.height==='number'&&d.height>0&&d.height<20000)f.style.height=Math.ceil(d.height)+'px';"
    "if(d.formstudio==='loaded'){f._n=(f._n||0)+1;if(f._n>1&&f.getBoundingClientRect().top<0)"
    "f.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})}"
    "})});</script>"
)


# The Command section's Copy button: hidden until this runs, so without JavaScript (or without the
# clipboard) the command is simply there to select. The change is announced to screen readers.
# The visitors' light/dark switch. The head part applies a remembered choice before anything is
# drawn (so there's no flash of the other mode); the body part shows the switch and handles it.
# The switch keeps one label with aria-pressed, and only its symbol changes.
_MODE_HEAD = (
    "<script>try{var m=localStorage.getItem('ps-mode');"
    "if(m==='dark'||m==='light')document.documentElement.dataset.theme=m}catch(e){}</script>"
)
_MODE_SCRIPT = (
    "<script>(function(){var r=document.documentElement,q=matchMedia('(prefers-color-scheme: dark)'),"
    "bs=document.querySelectorAll('[data-ps-mode]');function dark(){return (r.dataset.theme||(q.matches?'dark':'light'))==='dark'}"
    "function show(){bs.forEach(function(b){var d=dark();b.setAttribute('aria-pressed',String(d));"
    "b.textContent=d?'\u2600':'\u263e'})}"
    "bs.forEach(function(b){b.hidden=false;b.addEventListener('click',function(){var n=dark()?'light':'dark';"
    "r.dataset.theme=n;try{localStorage.setItem('ps-mode',n)}catch(e){}show()})});"
    "q.addEventListener&&q.addEventListener('change',show);show()})();</script>"
)

# Drop-downs in the menu open by themselves (<details>). This closes them on Escape, a press
# elsewhere or when the keyboard moves on, and keeps an open one inside the window.
_MENU_SCRIPT = (
    "<script>(function(){var ms=[].slice.call(document.querySelectorAll('.ps-menu,.ps-burger'));"
    "function shut(keep){ms.forEach(function(m){if(m!==keep)m.open=false})}"
    "document.addEventListener('click',function(e){shut(e.target.closest('.ps-menu,.ps-burger'))});"
    "document.addEventListener('focusin',function(e){shut(e.target.closest('.ps-menu,.ps-burger'))});"
    "document.addEventListener('keydown',function(e){if(e.key!=='Escape')return;"
    "ms.forEach(function(m){if(m.open){m.open=false;m.querySelector('summary').focus()}})});"
    "ms.forEach(function(m){m.addEventListener('toggle',function(){if(!m.open)return;"
    "var p=m.querySelector('.ps-menu__links,.ps-burger__links');p.style.translate='';var b=p.getBoundingClientRect(),"
    "w=document.documentElement.clientWidth,x=b.left<8?8-b.left:b.right>w-8?w-8-b.right:0;"
    "if(x)p.style.translate=x+'px 0'})})})();</script>"
)

_COPY_SCRIPT = (
    "<script>document.querySelectorAll('[data-ps-copy]').forEach(function(b){if(!navigator.clipboard)return;"
    "b.hidden=false;b.addEventListener('click',function(){var box=b.closest('[data-ps-code]'),"
    "s=box.querySelector('[role=status]');navigator.clipboard.writeText(box.querySelector('code').textContent)"
    ".then(function(){b.textContent='Copied';s.textContent='Copied to the clipboard';"
    "setTimeout(function(){b.textContent=b.getAttribute('data-ps-copy');s.textContent=''},2000)})})});</script>"
)


_SHOP_MARKS = ("data-ps-add=", "data-ps-make=", "data-ps-cart")

_IMG = re.compile(r"<img\b[^>]*>")
_ATTR = re.compile(r'\s([a-z-]+)="([^"]*)"')


_ONE_MODE = ("ps-only-light", "ps-only-dark", "ps-logo--has-dark", "ps-logo--dark")


def _responsive_images(
    markup: str, media: Mapping[str, Mapping[str, Any]], resolve: Any, dark: Mapping[str, str] | None = None
) -> str:
    """Give library images their smaller copies (srcset), their size (no layout shift once
    loaded), and the library's alt text when the section left it blank. An image with a dark version
    is followed by it, and base.css shows the one for the page's mode."""
    if not media and not dark:
        return markup
    dark_by_url = {resolve(image): resolve(other) for image, other in (dark or {}).items()}
    by_url = {resolve(path): item for path, item in media.items()}

    def both(match: re.Match[str]) -> str:
        tag = match.group(0)
        attrs = dict(_ATTR.findall(tag))
        other = dark_by_url.get(html.unescape(attrs.get("src", "")))
        if other is None or any(name in _ONE_MODE for name in attrs.get("class", "").split()):
            return fix(tag)
        light = fix(_with_class(tag, "ps-only-light"))
        # The same tag with the other image. It's always lazy: a hidden lazy image is never fetched.
        twin = re.sub(r'\s(?:src|srcset|sizes|width|height|id|loading|fetchpriority|alt)="[^"]*"', "", tag)
        # One of the two sets a size (a logo's height); both together are the light image's own shape.
        given = [key for key in ("width", "height") if key in attrs]
        size = f' {given[0]}="{attrs[given[0]]}"' if len(given) == 1 else ""
        alt = dict(_ATTR.findall(light)).get("alt", "")
        start = f'<img src="{html.escape(other)}" alt="{alt}" loading="lazy"{size}'
        return light + fix(_with_class(start + twin[len("<img") :], "ps-only-dark"))

    def fix(tag: str) -> str:
        attrs = dict(_ATTR.findall(tag))
        item = by_url.get(html.unescape(attrs.get("src", "")))
        if item is None:
            return tag
        extra = []
        if "srcset" not in attrs and item["variants"]:
            sources = [f"{resolve(v['path'])} {v['width']}w" for v in item["variants"]]
            sources.append(f"{resolve(item['path'])} {item['width']}w")
            extra.append(f'srcset="{html.escape(", ".join(sources))}"')
            extra.append('sizes="(min-width: 1200px) 1200px, 100vw"')
        if "width" not in attrs and "height" not in attrs and item["width"]:
            extra.append(f'width="{int(item["width"])}" height="{int(item["height"])}"')
        if attrs.get("alt") == "" and item.get("alt"):
            tag = tag.replace('alt=""', f'alt="{html.escape(item["alt"])}"', 1)
        if not extra:
            return tag
        end = -2 if tag.endswith("/>") else -1
        return f"{tag[:end].rstrip()} {' '.join(extra)}{tag[end:]}"

    return _IMG.sub(both, markup)


def _with_class(tag: str, name: str) -> str:
    if re.search(r'\sclass="', tag):
        return re.sub(r'(\sclass="[^"]*)"', rf'\1 {name}"', tag, count=1)
    return tag.replace("<img", f'<img class="{name}"', 1)


def _brand(site: SiteData, resolve: Any) -> dict[str, Any]:
    """`{{brand.logo}}`, `{{brand.logoDark}}`, `{{brand.mark}}` and `{{brand.modeSwitch}}` for sections."""
    files = logo(site.theme)
    return {
        "name": site.name,
        "logo": resolve(files["main"]) if "main" in files else "",
        "logoDark": resolve(files["dark"]) if "dark" in files and "main" in files else "",
        "mark": resolve(files["mark"]) if "mark" in files else "",
        "modeSwitch": mode_switch(site.theme),
    }


def _favicon(name: str, accent: str) -> str:
    """Until a site has its own icon: the first letter of its name on the accent colour."""
    from urllib.parse import quote

    from .brand import on_color

    letter = html.escape((name.strip()[:1] or "•").upper())
    colour = accent if re.fullmatch(r"#[0-9A-Fa-f]{6}", accent) else "#A34D26"
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
        f"<rect width='64' height='64' rx='14' fill='{colour}'/>"
        f"<text x='32' y='44' font-family='system-ui,sans-serif' font-size='36' font-weight='700' "
        f"text-anchor='middle' fill='{on_color(colour)}'>{letter}</text></svg>"
    )
    return f'<link rel="icon" href="data:image/svg+xml,{quote(svg)}">'


def _share_tags(
    site: SiteData,
    page: PageData,
    item: Mapping[str, Any],
    publish: PublishInfo | None,
    title: str,
    description: str,
) -> str:
    """Open Graph and Twitter tags, and the canonical address when the site's address is known."""
    tags = [
        f'<meta property="og:title" content="{html.escape(title)}">',
        f'<meta property="og:site_name" content="{html.escape(site.name)}">',
        f'<meta property="og:type" content="{"article" if item else "website"}">',
    ]
    if description:
        tags.append(f'<meta property="og:description" content="{html.escape(description)}">')
    if publish and publish.origin:
        address = publish.origin.rstrip("/") + (publish.path if publish.path.endswith("/") else publish.path + "/")
        address = address if publish.path != "/" else publish.origin.rstrip("/") + "/"
        tags.append(f'<link rel="canonical" href="{html.escape(address)}">')
        tags.append(f'<meta property="og:url" content="{html.escape(address)}">')
        raw_image = (
            str(page.seo.get("image") or "")
            or (str(item.get("_coverPath") or "") if item else "")
            or publish.share_image
        )
        image = safe_url(raw_image)
        if image and not image.startswith(("http://", "https://")):
            image = publish.origin.rstrip("/") + "/" + image.lstrip("/")
        if image:
            tags.append(f'<meta property="og:image" content="{html.escape(image)}">')
            tags.append('<meta name="twitter:card" content="summary_large_image">')
    return "\n".join(tags)


def render_page(
    site: SiteData,
    page: PageData,
    sections: list[SectionData],
    library: Library,
    *,
    base: str = "",
    theme_resolve: Any = None,
    item: ItemData | None = None,
    publish: PublishInfo | None = None,
    archive: Mapping[str, str] | None = None,
    resolve: Callable[[str], str] | None = None,
) -> str:
    """A whole page. `archive` makes a blog page a category or tag page:
    `{"category": …}` or `{"tag": …}`, with its `name` for headings."""
    resolve = resolve or (relative_resolver(publish.path) if publish else url_resolver(base))
    shared, item_values = page_context(site, page, resolve, item=item, publish=publish)
    if archive:
        shared["_archive"] = dict(archive)
    return _assemble(site, page, sections, library, shared, item_values, resolve, theme_resolve, publish)


def page_context(
    site: SiteData, page: PageData, resolve: Any, *, item: ItemData | None = None, publish: PublishInfo | None = None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """What every section on a page can use (site values, menu, the item on an item page)."""
    custom_values = prepare(site.globals_schema, site.globals, lambda u: u) if site.globals_schema else {}
    nav = _nav(site, page, resolve, published_only=publish is not None, values={**site.globals, **custom_values})
    item_values: dict[str, Any] = {}
    item_collection = (
        next((c for c in site.collections if c.item_page == page.id), None) if page.item_template else None
    )
    if item_collection is not None:
        shown = item or sample_item(item_collection)
        item_values = prepare_item(item_collection, shown, resolve, site.media)
        item_values["collection"] = {"name": item_collection.name, "url": resolve(item_collection.path)}
        link_archives(item_values, archive_base(site.pages, item_collection.id, drafts=publish is None), resolve)
    custom = prepare(site.globals_schema, site.globals, resolve) if site.globals_schema else {}
    shared = {
        "globals": {**site.globals, **custom},
        "site": {"name": site.name},
        "brand": _brand(site, resolve),
        "page": {"title": page.title, "slug": page.slug},
        "nav": nav,
        "navLong": len(nav) > 2,
        "shopCart": site.shop.get("cart", ""),
        "home": resolve("/"),
        "formAction": resolve("/_ps/form").rstrip("/"),  # where Contact form sections send (forms.py)
        # Search sections without JavaScript search the site's own address on DuckDuckGo (search.py).
        "searchSite": urlsplit(publish.origin).netloc if publish and publish.origin else "",
        "year": datetime.now(UTC).year,
        "item": item_values,
        "preview": publish is None,
        "_site": site,
        "_blog": page.blog,
    }
    shared["item"] = fill_globals(item_values, {**site.globals, **custom}) if item_values else {}
    return shared, item_values


def render_one(
    component: Component, section: SectionData, site: SiteData, shared: Mapping[str, Any], resolve: Any
) -> str:
    """One section, as it appears on a page (the visual editor draws live blocks with this)."""
    return _responsive_images(
        render_section(component, section, shared, resolve), site.media, resolve, site.dark_images
    )


_LAZY_IMG = re.compile(r'<img\b[^>]*\bloading="lazy"[^>]*>')


def _first_image_eager(main: list[str]) -> None:
    """The page's main image, when it's in the first two sections, loads at once (the browser's
    largest paint), not lazily: a post list or gallery near the top shouldn't wait to be scrolled to.
    Nothing changes when a section already marks its own image as the one to fetch first."""
    if any('fetchpriority="high"' in part for part in main):
        return
    for i, part in enumerate(main[:2]):
        found = _LAZY_IMG.search(part)
        if found:
            tag = found.group(0).replace(' loading="lazy"', ' fetchpriority="high"', 1)
            main[i] = part[: found.start()] + tag + part[found.end() :]
            return


def _assemble(
    site: SiteData,
    page: PageData,
    sections: list[SectionData],
    library: Library,
    shared: dict[str, Any],
    item_values: dict[str, Any],
    resolve: Any,
    theme_resolve: Any,
    publish: PublishInfo | None,
) -> str:
    header: list[str] = []
    main: list[str] = []
    footer: list[str] = []
    used: dict[str, Component] = {}
    design_css: str | None = None
    for section in sections:
        if section.component_id == CSS_PIECE:
            design_css = str(section.values.get("css") or "")
            continue
        if section.component_id == HTML_PIECE:
            piece = resolve_refs(str(section.values.get("html") or ""), resolve)
            main.append(_responsive_images(piece, site.media, resolve, site.dark_images))
            # Sections first placed as HTML keep their own classes, so bring their styles along.
            for found in _COMPONENT_CLASS.findall(piece):
                match = next((c for c in library.all() if c.css_class == f"ps-c-{found}"), None)
                if match is not None:
                    used[match.id] = match
            continue
        component = library.get(section.component_id)
        if component is None:  # a pack removed or turned off: a note in the preview, nothing when published
            if publish is None:
                main.append(_MISSING.format(name=html.escape(section.component_id)))
            continue
        used[component.id] = component
        target = {"header": header, "footer": footer}.get(component.placement, main)
        target.append(render_one(component, section, site, shared, resolve))

    component_css = "\n".join(
        f".{c.css_class} {{\n{c.css if c.source == 'core' else resolve_css_urls(c.css, resolve)}\n}}"
        for c in used.values()
        if c.css.strip()
    )
    description = str(page.seo.get("description") or site.globals.get("description") or "")
    if item_values:
        page_title = str(item_values.get("title") or page.title)
        description = str(item_values.get("summary") or description)
    else:
        page_title = page.title
    title = page_title if page.slug == "/" and page_title == site.name else f"{page_title} · {site.name}"
    feeds = "".join(
        f'<link rel="alternate" type="application/rss+xml" title="{html.escape(c.name)}" '
        f'href="{html.escape(resolve(c.path + "/feed.xml"))}">'
        for c in site.collections
        if c.feed
    )
    accent = str((site.theme.get("colors") or {}).get("light", {}).get("accent", "#A34D26"))
    mark = logo(site.theme).get("mark", "")
    share = _share_tags(site, page, item_values, publish, page_title, description)
    scripts = page_scripts([*header, *main, *footer], library, reveal=reveal(site.theme))
    head = [
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{html.escape(title)}</title>",
        f'<meta name="description" content="{html.escape(description)}">' if description else "",
        '<meta name="robots" content="noindex">' if page.seo.get("noindex") else "",
        f'<meta name="theme-color" content="{html.escape(accent)}">',
        f'<link rel="icon" href="{html.escape(resolve(mark))}">' if mark else _favicon(site.name, accent),
        _MODE_HEAD if publish and mode_switch(site.theme) else "",
        share,
        feeds,
        font_preloads(site.theme, theme_resolve or resolve),
        f"<style>\n{_BASE_CSS}\n{theme_css(site.theme, theme_resolve or resolve)}\n{component_css}\n"
        + (resolve_css_urls(design_css, resolve) + "\n" if design_css else "")
        + "</style>",
        *scripts.head(resolve),
        publish.analytics if publish else "",
    ]
    _first_image_eager(main)
    body = [
        '<a class="ps-skip" href="#main">Skip to content</a>',
        *header,
        '<main id="main" class="ps-design">' if design_css is not None else '<main id="main">',
        *main,
        "</main>",
        *footer,
    ]
    if any("data-ps-frame=" in part for part in main):
        body.append(_FRAME_SCRIPT)
    body += scripts.body(resolve)
    if publish and any("data-ps-mode" in part for part in (*header, *main, *footer)):
        body.append(_MODE_SCRIPT)
    if publish and any('class="ps-menu"' in part or 'class="ps-burger"' in part for part in header):
        body.append(_MENU_SCRIPT)
    if any("data-ps-copy=" in part for part in main):
        body.append(_COPY_SCRIPT)
    if publish and site.shop.get("store") and any(m in part for part in (*header, *main) for m in _SHOP_MARKS):
        body.append(f'<script src="{resolve("/_ps/shop.js")}" data-store="{html.escape(site.shop["store"])}"></script>')
    entrance = motion(site.theme)
    motion_attr = f' data-ps-motion="{entrance}"' if entrance != "none" else ""
    return (
        f'<!doctype html>\n<html lang="{html.escape(site.lang)}"{motion_attr}>\n<head>\n'
        + "\n".join(h for h in head if h)
        + "\n</head>\n<body>\n"
        + "\n".join(body)
        + "\n</body>\n</html>\n"
    )
