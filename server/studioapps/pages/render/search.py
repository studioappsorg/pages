"""Site search (0.20).

Publishing writes `_ps/search.json`: every published page's and post's title, a short
description and its words, taken from the page as visitors see it (only what's inside `<main>`,
without menus, forms or scripts). The Search section's script (search.js) loads it the first time
someone searches and looks through it in the browser, so search works on any host, with no server.

Without JavaScript, the Search section's form goes to DuckDuckGo, limited to the site's own
address (when the address is set in Settings → Site).
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from typing import Any

SEARCH_MARK = "data-ps-search"
"""Pages with a Search section carry this, so they get search.js and the site gets an index."""

_SKIP = frozenset({"script", "style", "noscript", "template", "svg", "nav", "form", "button", "select", "textarea"})
_VOID = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
)
_MAX_TEXT = 8000
"""Characters of a page's words kept in the index: enough for long articles, small enough to load fast."""


class _PageText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []  # (tag, skipped), for elements that close
        self.in_main = 0
        self.in_title = False
        self.in_h1 = 0
        self.title: list[str] = []
        self.h1: list[str] = []
        self.words: list[str] = []
        self.description = ""

    @property
    def skipping(self) -> bool:
        return any(skipped for _, skipped in self.stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = dict(attrs)
        if tag == "meta" and found.get("name") == "description":
            self.description = (found.get("content") or "").strip()
        if tag in _VOID:
            if tag in ("br", "hr", "img") and self.in_main and not self.skipping:
                self.words.append(" ")
            return
        skipped = tag in _SKIP or found.get("aria-hidden") == "true" or "hidden" in found
        self.stack.append((tag, skipped))
        if tag == "main":
            self.in_main += 1
        elif tag == "title":
            self.in_title = True
        elif tag == "h1" and self.in_main:
            self.in_h1 += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID or not any(t == tag for t, _ in self.stack):
            return
        while self.stack:
            top, _ = self.stack.pop()
            if top == "main":
                self.in_main -= 1
            elif top == "title":
                self.in_title = False
            elif top == "h1" and self.in_h1:
                self.in_h1 -= 1
            if top == tag:
                break
        if self.in_main:
            self.words.append(" ")  # block ends separate words ("Heading" + "Text" isn't "HeadingText")

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title.append(data)
        if not self.in_main or self.skipping:
            return
        self.words.append(data)
        if self.in_h1:
            self.h1.append(data)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def entry(path: str, page_html: str) -> dict[str, str] | None:
    """One page in the index: `u` its address (relative to the site's root), `t` its title, `d` a
    short description, `x` its words. None when the page has nothing to find."""
    parser = _PageText()
    parser.feed(page_html)
    parser.close()
    text = _squash("".join(parser.words))
    # The page's <title> is "Page · Site" (the home page: just the site's name).
    title = _squash("".join(parser.title)).rsplit(" · ", 1)[0] or _squash("".join(parser.h1))
    if not text and not title:
        return None
    description = parser.description or text[:200].rsplit(" ", 1)[0] + ("…" if len(text) > 200 else "")
    url = path.strip("/")
    return {"u": url + "/" if url else "", "t": title, "d": _squash(description), "x": text[:_MAX_TEXT]}


def index_json(entries: list[dict[str, Any]]) -> str:
    """`_ps/search.json`: the pages, in the order they're listed in the site."""
    return json.dumps({"pages": entries}, ensure_ascii=False, separators=(",", ":"))
