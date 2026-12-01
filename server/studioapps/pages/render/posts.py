"""Blogs (0.17): which posts a list shows, its paging, the posts index the browser pages through, and
category and tag pages.

- A **blog page** (Page settings → Blog) names a collection and, optionally, a category or tag. Post
  lists on it show those posts unless they choose their own.
- A **post list** with *Posts at a time* shows the first page in the HTML. Its other pages are drawn in
  the browser from `/_ps/posts/<collection>.json` (posts.js), with the list's own repeated template.
- **Category and tag pages** (`/blog/category/<name>/`) are the blog page again, showing only those
  posts; a post's category and tags link to them.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from .items import CollectionData, ItemData, prepare_item, visible
from .placeholders import Markup, each_body

INDEX_TYPES = frozenset({"text", "image", "link", "select", "toggle", "number", "date", "tags", "video"})
"""Fields that go into the posts index: short ones (no article bodies, no rich text)."""
_SLUG = re.compile(r"[^a-z0-9]+")


def slug(text: str) -> str:
    return _SLUG.sub("-", text.casefold()).strip("-")[:60] or "other"


def root_address(url: str) -> str:
    """An address relative to the site's root, as the published pages write them ("blog/post/"); the
    browser puts the site's own address in front."""
    if url.startswith(("#", "?", "//")) or ":" in url.split("/")[0]:
        return url
    cut = min((i for i in (url.find("#"), url.find("?")) if i != -1), default=len(url))
    path, rest = url[:cut].lstrip("/"), url[cut:]
    if path and "." not in path.rsplit("/", 1)[-1] and not path.endswith("/"):
        path += "/"
    return path + rest


@dataclass(frozen=True, slots=True)
class Blog:
    """A page's blog settings."""

    collection: str = ""
    category: str = ""
    tag: str = ""
    archives: bool = False

    @classmethod
    def of(cls, raw: Any) -> Blog:
        raw = raw if isinstance(raw, Mapping) else {}
        return cls(
            collection=str(raw.get("collection") or "")[:80],
            category=str(raw.get("category") or "").strip()[:80],
            tag=str(raw.get("tag") or "").strip()[:80],
            archives=bool(raw.get("archives")),
        )

    def as_dict(self) -> dict[str, Any]:
        return {"collection": self.collection, "category": self.category, "tag": self.tag, "archives": self.archives}


def archive_base(pages: Any, collection_id: str, *, drafts: bool = False) -> str | None:
    """Where a collection's category and tag pages live: under the first blog page that shows all of
    its posts and has them turned on (published, unless `drafts`: the editor's preview)."""
    for page in pages:
        blog = Blog.of(getattr(page, "blog", None))
        whole = blog.collection == collection_id and blog.archives and not blog.category and not blog.tag
        if whole and not page.item_template and (drafts or page.status == "published"):
            return str(page.slug)
    return None


def archive_url(base: str, kind: str, name: str) -> str:
    return f"{base.rstrip('/')}/{kind}/{slug(name)}"


def link_archives(values: dict[str, Any], base: str | None, resolve: Any) -> dict[str, Any]:
    """Give a prepared post `categoryUrl` and a `url` for each tag, when there are category pages."""
    category = str(values.get("category") or "").strip()
    values["categoryUrl"] = resolve(archive_url(base, "category", category)) if base and category else ""
    if isinstance(values.get("tags"), list):
        values["tags"] = [
            {**t, "url": resolve(archive_url(base, "tag", str(t.get("name") or ""))) if base else ""}
            for t in values["tags"]
            if isinstance(t, Mapping)
        ]
    return values


def archive_pages(site: Any, *, drafts: bool = False) -> list[tuple[str, Any, dict[str, str]]]:
    """Every category and tag page: `(address, blog page, archive)` where archive is
    `{"category": …, "name": …}` or `{"tag": …, "name": …}`. The page's title names it."""
    out: list[tuple[str, Any, dict[str, str]]] = []
    for page in site.pages:
        blog = Blog.of(page.blog)
        collection = site.collection(blog.collection) if blog.collection else None
        if collection is None or archive_base(site.pages, collection.id, drafts=drafts) != page.slug:
            continue
        for name in categories(collection):
            out.append((archive_url(page.slug, "category", name), replace(page, title=f"{name} · {page.title}"),
                        {"category": name, "name": name}))  # fmt: skip
        for name in tags(collection):
            out.append((archive_url(page.slug, "tag", name), replace(page, title=f"#{name} · {page.title}"),
                        {"tag": name, "name": f"#{name}"}))  # fmt: skip
    return out


def tags_of(item: ItemData) -> set[str]:
    raw = item.values.get("tags")
    names = [str(t) for t in raw] if isinstance(raw, list) else str(raw or "").split(",")
    return {n.strip().casefold() for n in names if n.strip()}


def filtered(collection: CollectionData, category: str = "", tag: str = "") -> list[ItemData]:
    items = visible(collection)
    if category.strip():
        want = category.strip().casefold()
        items = [i for i in items if str(i.values.get("category", "")).strip().casefold() == want]
    if tag.strip():
        items = [i for i in items if tag.strip().casefold() in tags_of(i)]
    return items


def categories(collection: CollectionData) -> list[str]:
    seen: dict[str, str] = {}
    for item in visible(collection):
        name = str(item.values.get("category") or "").strip()
        if name:
            seen.setdefault(slug(name), name)
    return list(seen.values())


def tags(collection: CollectionData) -> list[str]:
    seen: dict[str, str] = {}
    for item in visible(collection):
        raw = item.values.get("tags")
        for name in [str(t) for t in raw] if isinstance(raw, list) else str(raw or "").split(","):
            if name.strip():
                seen.setdefault(slug(name), name.strip())
    return list(seen.values())


def post_index(
    collection: CollectionData, media: Mapping[str, Mapping[str, Any]], archives: str | None
) -> dict[str, Any]:
    """Every published post's short fields, for paging in the browser. Addresses are relative to the
    site's root; `version` changes whenever the posts do."""
    keep = {f["key"] for f in collection.fields if f["type"] in INDEX_TYPES}
    keep |= {"id", "slug", "url", "date", "dateISO", "categoryUrl"}
    posts = []
    for item in visible(collection):
        values = link_archives(prepare_item(collection, item, root_address, media), archives, root_address)
        posts.append({k: (str(v) if isinstance(v, Markup) else v) for k, v in values.items() if k in keep})
    urls = sorted(
        {f["key"] for f in collection.fields if f["type"] in ("image", "link", "video")} | {"url", "categoryUrl"}
    )
    body = json.dumps(posts, sort_keys=True, ensure_ascii=False)
    version = hashlib.sha256(body.encode()).hexdigest()[:12]
    return {"version": version, "collection": collection.id, "urls": urls, "posts": posts}


def index_json(collection: CollectionData, media: Mapping[str, Mapping[str, Any]], archives: str | None) -> str:
    return json.dumps(post_index(collection, media, archives), ensure_ascii=False, separators=(",", ":"))


def paging(
    *,
    collection: CollectionData,
    template: str,
    key: str,
    total: int,
    per_page: int,
    mode: str,
    category: str,
    tag: str,
    outer: Mapping[str, Any],
    version: str,
) -> tuple[dict[str, Any] | str, str]:
    """`(pager value, paging config)` for a post list: what `{{> pager}}` draws, and what posts.js
    needs to draw the other pages (empty when there's only one page or no page links)."""
    pages = max(1, math.ceil(total / per_page)) if per_page > 0 else 1
    if mode == "none" or pages < 2:
        return "", ""
    body = each_body(template, key)
    # Named after the list, so two lists' page links can be told apart ("Pages of All posts").
    pager = {"mode": mode, "pages": pages, "label": str(outer.get("heading") or "")}
    if body is None:
        return pager, ""
    config = {
        "index": collection.id, "version": version, "category": category, "tag": tag, "perPage": per_page,
        "mode": mode, "pages": pages, "template": body,
        "outer": {k: (str(v) if isinstance(v, Markup) else v) for k, v in outer.items()
                  if isinstance(v, str | int | float | bool) and not k.startswith("_")},
    }  # fmt: skip
    return pager, json.dumps(config, ensure_ascii=False, separators=(",", ":"))
