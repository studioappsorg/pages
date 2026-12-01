"""Checks for components that arrive with templates from libraries and shares.

Core components ship with the app and are trusted. Anything else is checked twice:

1. **When the template is installed**, its HTML is rebuilt keeping only allowed elements and
   attributes (no scripts, no event handlers, no inline styles, no frames or forms), and its CSS is
   refused if it could escape its own section or load anything from elsewhere. What was taken out
   goes into the import report.
2. **Every time it's rendered**, the finished HTML of its sections goes through nh3 with the same
   allow-list, so even a component stored before a check existed can't add a script or a
   `javascript:` link.
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Any

import nh3

from .fields import safe_url

# Elements a component may use: page structure, text, lists, tables, images and video.
ALLOWED_TAGS = {
    "section", "div", "span", "header", "footer", "nav", "article", "aside", "figure", "figcaption",
    "h1", "h2", "h3", "h4", "h5", "h6", "p", "a", "img", "picture", "source", "video", "ul", "ol", "li",
    "dl", "dt", "dd", "blockquote", "q", "cite", "strong", "em", "b", "i", "u", "s", "small", "mark", "sub",
    "sup", "br", "hr", "code", "pre", "kbd", "abbr", "time", "address", "details", "summary", "table", "thead",
    "tbody", "tfoot", "tr", "th", "td", "caption", "colgroup", "col",
}  # fmt: skip
GENERIC_ATTRS = {"class", "id", "role", "title", "lang", "dir", "hidden"}
TAG_ATTRS: dict[str, set[str]] = {
    "a": {"href", "rel", "download"},
    "img": {"src", "srcset", "sizes", "alt", "width", "height", "loading", "decoding", "fetchpriority"},
    "source": {"src", "srcset", "sizes", "type", "media", "width", "height"},
    "video": {"src", "poster", "autoplay", "muted", "loop", "playsinline", "controls", "preload", "width", "height"},
    "time": {"datetime"},
    "th": {"colspan", "rowspan", "scope"},
    "td": {"colspan", "rowspan"},
    "col": {"span"},
    "ol": {"start", "reversed"},
    "details": {"open"},
    "blockquote": {"cite"},
    "q": {"cite"},
}
URL_ATTRS = {"href", "src", "poster", "cite"}
_PREFIXES = ("aria-", "data-")
_SCHEMES = {"http", "https", "mailto", "tel"}


# --------------------------------------------------------------------------- HTML at install time

_PLACEHOLDER = re.compile(r"\{\{.*?\}\}", re.DOTALL)


def _attr_allowed(tag: str, name: str) -> bool:
    return name in GENERIC_ATTRS or name in TAG_ATTRS.get(tag, set()) or name.startswith(_PREFIXES)


# Alpine.js's attributes (x-data, x-show, @click, :class…), kept only for packs whose scripts the
# owner approved (Alpine runs them as JavaScript).
_ALPINE_ATTR = re.compile(r"^(?:x-[a-z][a-z0-9:._-]*|@[a-z][a-z0-9:._-]*|:[a-z][a-z0-9:._-]*)$")


class _Rebuilder(HTMLParser):
    def __init__(self, tokens: dict[str, str], scripting: bool = False) -> None:
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self.removed: list[str] = []
        self.tokens = tokens
        self.scripting = scripting
        self.skip_depth = 0  # inside <script>, <style>, … everything is dropped

    def _attrs(self, tag: str, attrs: list[tuple[str, str | None]]) -> str:
        parts = []
        for name, value in attrs:
            if name in self.tokens:  # a placeholder block between attributes ({{#if x}}…)
                parts.append(name)
                continue
            scripted = self.scripting and (_ALPINE_ATTR.match(name) or (tag == "button" and name == "type"))
            if not _attr_allowed(tag, name) and not scripted:
                self.removed.append(f"<{tag} {name}>")
                continue
            if value is None:
                parts.append(name)
                continue
            has_placeholder = any(t in value for t in self.tokens)
            if name in URL_ATTRS and not has_placeholder and not safe_url(html.unescape(value)):
                self.removed.append(f"<{tag} {name}> with an unsafe address")
                continue
            if name in URL_ATTRS and has_placeholder:
                # A placeholder must be the whole address (or after a safe prefix), so a template
                # can't write "javascript:{{x}}".
                literal = value
                for t in self.tokens:
                    literal = literal.replace(t, "")
                if literal and not safe_url(html.unescape(literal)):
                    self.removed.append(f"<{tag} {name}> with an unsafe address")
                    continue
            parts.append(f'{name}="{html.escape(value, quote=True)}"')
        return (" " + " ".join(parts)) if parts else ""

    def _allowed_tag(self, tag: str) -> bool:
        return tag in ALLOWED_TAGS or (self.scripting and tag == "button")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.skip_depth or not self._allowed_tag(tag):
            if not self.skip_depth:
                self.removed.append(f"<{tag}>")
            if tag in ("script", "style", "template", "noscript", "svg", "math", "iframe", "object", "textarea"):
                self.skip_depth += 1
            return
        self.out.append(f"<{tag}{self._attrs(tag, attrs)}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "template", "noscript", "svg", "math", "iframe", "object", "textarea"):
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if self.skip_depth or not self._allowed_tag(tag):
            return
        self.out.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.out.append(data.replace("<", "&lt;"))

    def handle_entityref(self, name: str) -> None:
        if not self.skip_depth:
            self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if not self.skip_depth:
            self.out.append(f"&#{name};")

    def handle_comment(self, data: str) -> None:
        pass  # comments are dropped

    def handle_decl(self, decl: str) -> None:
        self.removed.append("a declaration")

    def handle_pi(self, data: str) -> None:
        self.removed.append("a processing instruction")

    def unknown_decl(self, data: str) -> None:
        self.removed.append("a declaration")


def clean_component_html(source: str, scripting: bool = False) -> tuple[str, list[str]]:
    """Rebuild a template component's HTML with only allowed elements and attributes, keeping its
    placeholders. Returns the clean HTML and what was removed. With `scripting` (a pack whose
    scripts the owner approved), Alpine.js's attributes are kept too; `<script>` and `on…` never are."""
    tokens: dict[str, str] = {}

    def stash(match: re.Match[str]) -> str:
        key = f"psph{len(tokens)}x"
        tokens[key] = match.group(0)
        return key

    parser = _Rebuilder(tokens, scripting)
    parser.feed(_PLACEHOLDER.sub(stash, source))
    parser.close()
    out = "".join(parser.out)
    for key in sorted(tokens, key=len, reverse=True):
        out = out.replace(key, tokens[key])
    return out, sorted(set(parser.removed))


# --------------------------------------------------------------------------- CSS at install time

_FORBIDDEN_CSS = ("@import", "expression(", "javascript:", "behavior:", "-moz-binding", "</style", "@namespace")
_URL = re.compile(r"url\(\s*([\"']?)(.*?)\1\s*\)", re.IGNORECASE | re.DOTALL)
_ASSET_URL = re.compile(r"^assets/[A-Za-z0-9][A-Za-z0-9._/-]{0,200}$")


def check_css(css: str) -> str | None:
    """Why this CSS can't be used, or None if it's fine. Braces must balance (so it can't close its
    section's scope and style the rest of the page), escapes are only allowed inside strings, and
    url() may only point at the template's own assets/."""
    outside: list[str] = []
    depth, i, n = 0, 0, len(css)
    while i < n:
        ch = css[i]
        if css.startswith("/*", i):
            end = css.find("*/", i + 2)
            if end == -1:
                return "a comment is never closed"
            i = end + 2
            continue
        if ch in "\"'":
            j = i + 1
            while j < n and css[j] != ch:
                if css[j] == "\\":
                    j += 1
                elif css[j] == "\n":
                    return "a string runs past the end of its line"
                j += 1
            if j >= n:
                return "a string is never closed"
            outside.append('""')
            i = j + 1
            continue
        if ch == "\\":
            return "it uses escapes outside strings"
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return "it closes more braces than it opens"
        outside.append(ch)
        i += 1
    if depth != 0:
        return "its braces don't balance"
    text = "".join(outside).lower()
    for bad in _FORBIDDEN_CSS:
        if bad in text:
            return f"it uses {bad.rstrip('(:')}"
    for match in _URL.finditer(css):
        if not _ASSET_URL.match(match.group(2).strip()):
            return "url() may only point at the template's own assets/ folder"
    return None


def resolve_css_urls(css: str, resolve: Any) -> str:
    """Point url("assets/…") at the site's assets wherever the page is."""
    return _URL.sub(lambda m: f'url("{resolve(m.group(2).strip())}")', css)


# --------------------------------------------------------------------------- HTML at render time

_NH3_ATTRS = {tag: (GENERIC_ATTRS | extra) for tag, extra in TAG_ATTRS.items()}
_NH3_ATTRS["*"] = set(GENERIC_ATTRS)


def clean_output(markup: str) -> str:
    """The rendered HTML of a template component's section, cleaned with nh3."""
    return str(
        nh3.clean(
            markup,
            tags=ALLOWED_TAGS,
            attributes=_NH3_ATTRS,
            generic_attribute_prefixes=set(_PREFIXES),
            url_schemes=_SCHEMES,
            link_rel=None,
            strip_comments=True,
        )
    )
