"""Scripts on pages: known libraries, and the small scripts sections bring.

Only two kinds of JavaScript ever reach a page:

- **Known libraries** (`core-libraries/<id>/`): jQuery, Alpine.js, Swiper, GLightbox and Motion,
  pinned to a version, served from the site itself (`_ps/lib/<id>-<version>/…`), never a CDN.
- **Section scripts**: a variation's `section.js`, run once for each section in that variation.
  It's the body of a function given `el` (the section) and `ps` (helpers below).

Both are files (`_ps/…`): a page has no inline script of its own here, so the preview can allow
scripts from the app itself only. A section that has a script is marked
`data-ps-script="core/slider#slides"`; the runner (`_ps/ps.js`) finds those and runs each script,
after the libraries it needs have loaded. Without JavaScript, sections still show their content.

Templates can't bring scripts until packs can be approved (0.14): their variations' scripts and
library requirements are left out when they're installed.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .search import SEARCH_MARK

if TYPE_CHECKING:
    from .components import Library

LIBRARY_ID = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
_MARK = re.compile(r'data-ps-script="([a-z0-9/#-]{3,120})"')


@dataclass(frozen=True, slots=True)
class ScriptLibrary:
    id: str
    name: str
    version: str
    license: str
    homepage: str
    purpose: str
    js: tuple[str, ...]
    css: tuple[str, ...]
    folder: Path

    @property
    def path(self) -> str:
        """Where its files are served, under the site: `_ps/lib/swiper-14.5.0/`."""
        return f"_ps/lib/{self.id}-{self.version}/"

    def summary(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "version": self.version, "license": self.license,
                "homepage": self.homepage, "for": self.purpose}  # fmt: skip


def load_libraries(folder: Path) -> dict[str, ScriptLibrary]:
    out: dict[str, ScriptLibrary] = {}
    if not folder.is_dir():
        return out
    for meta in sorted(folder.glob("*/library.json")):
        data = json.loads(meta.read_text(encoding="utf-8"))
        lid = str(data["id"])
        if not LIBRARY_ID.match(lid) or lid != meta.parent.name:
            raise ValueError(f"{meta}: id must match its folder")
        files = [*data.get("js", []), *data.get("css", [])]
        if not all((meta.parent / f).is_file() and "/" not in f for f in files):
            raise ValueError(f"{meta}: a listed file is missing")
        out[lid] = ScriptLibrary(
            id=lid, name=str(data["name"]), version=str(data["version"]), license=str(data["license"]),
            homepage=str(data.get("homepage", "")), purpose=str(data.get("for", "")),
            js=tuple(data.get("js", [])), css=tuple(data.get("css", [])), folder=meta.parent,
        )  # fmt: skip
    return out


# --------------------------------------------------------------------------- the runner

RUNNER = """/* Pages: runs each section's script once its libraries have loaded. */
(function () {
  var scripts = {};
  var reduced = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  var me = document.currentScript;
  var base = me && me.src ? me.src.replace(/_ps\\/ps\\.js(\\?.*)?$/, '') : '/';
  function answer(r) {
    return r.text().then(function (text) {
      var data = null;
      try { data = text ? JSON.parse(text) : null; } catch (e) { data = text; }
      if (!r.ok) {
        var error = new Error((data && data.error) || ('The API answered ' + r.status));
        error.status = r.status;
        throw error;
      }
      return data;
    });
  }
  var ps = {
    reducedMotion: reduced,
    dark: function () {
      var t = document.documentElement.dataset.theme;
      return t ? t === 'dark' : !!(window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches);
    },
    /* One of the site's connections (Settings → Connections), through the site's own address:
       the key stays on the server. ps.api('ephemeris', '/positions', { date: '2026-12-01' }) */
    api: function (name, path, params, options) {
      var o = options || {};
      var query = params ? '?' + new URLSearchParams(params).toString() : '';
      var url = base + '_ps/api/' + encodeURIComponent(name) + (path.charAt(0) === '/' ? path : '/' + path) + query;
      return fetch(url, {
        method: o.body ? 'POST' : 'GET', credentials: 'same-origin',
        headers: o.body ? { 'Content-Type': 'application/json' } : {},
        body: o.body ? JSON.stringify(o.body) : undefined
      }).then(answer);
    },
    /* A public API, directly (the site lists the addresses its scripts may reach). */
    fetch: function (url, options) { return fetch(url, options).then(answer); }
  };
  window.PS = {
    section: function (key, run) { scripts[key] = run; },
    start: function () {
      document.querySelectorAll('[data-ps-script]').forEach(function (el) {
        var run = scripts[el.getAttribute('data-ps-script')];
        if (!run || el.psStarted) return;
        el.psStarted = true;
        try { run(el, ps); } catch (e) { if (window.console) console.error('Section script:', e); }
      });
    }
  };
})();
"""

START = "PS.start();\n"

POSTS = resources.files("studioapps.pages.render").joinpath("posts.js").read_text(encoding="utf-8")
"""Lists of posts that page in the browser (posts.py)."""

SEARCH = resources.files("studioapps.pages.render").joinpath("search.js").read_text(encoding="utf-8")
"""Site search, in the browser (search.py)."""

SHOP = resources.files("studioapps.pages.render").joinpath("shop.js").read_text(encoding="utf-8")
"""The shop's cart, over the page (shop.py)."""

VISITS = resources.files("studioapps.pages.render").joinpath("visits.js").read_text(encoding="utf-8")
"""The cookie question and detailed visits, for sites that turn them on (tracking.py)."""

# Sections gently appear as they scroll into view (Brand → Visitors), with Motion. Content already
# on screen is left alone; nothing is hidden without JavaScript or with reduced motion.
REVEAL = """/* Pages: sections enter as they scroll into view (Motion): fade, rise or slide, the items of
   a grid or list one after another. Content already on screen is left alone; nothing is hidden
   without JavaScript or for visitors who ask for reduced motion. */
(function () {
  if (!window.Motion || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches)) return;
  var kind = document.documentElement.getAttribute('data-ps-motion') || 'rise';
  var from = { fade: 'none', rise: 'translateY(24px)', slide: 'translateX(-32px)' }[kind] || 'translateY(24px)';
  var ITEMS = 'ul[role="list"] > li, ol > li, dl > div';
  var below = [].filter.call(document.querySelectorAll('main .ps-section'), function (el) {
    return el.getBoundingClientRect().top > window.innerHeight;
  });
  below.forEach(function (el) {
    // A grid of cards or a list of items enters one item after another; anything else at once.
    var items = [].slice.call(el.querySelectorAll(ITEMS), 0, 12);
    var parts = items.length > 1 ? items : [el];
    parts.forEach(function (p) { p.style.opacity = '0'; });
    Motion.inView(el, function () {
      if (items.length > 1) { el.style.opacity = '1'; }
      Motion.animate(parts, { opacity: [0, 1], transform: [from, 'none'] },
        { duration: 0.6, ease: 'easeOut', delay: items.length > 1 ? Motion.stagger(0.08) : 0 });
    }, { amount: 0.15 });
  });
})();
"""


def script_key(component_id: str, variation_id: str) -> str:
    return f"{component_id}#{variation_id}"


def _script_file(key: str) -> str:
    return "_ps/sections/" + key.replace("/", "--").replace("#", "--") + ".js"


def section_script(key: str, body: str) -> str:
    return f"PS.section({json.dumps(key)}, function (el, ps) {{\n{body.rstrip()}\n}});\n"


# --------------------------------------------------------------------------- what a page needs


@dataclass(frozen=True, slots=True)
class PageScripts:
    libraries: tuple[ScriptLibrary, ...]
    sections: tuple[str, ...]  # script keys
    reveal: bool
    posts: bool = False  # lists of posts that page in the browser (posts.js)
    search: bool = False  # a Search section (search.js)

    @property
    def empty(self) -> bool:
        return not self.libraries and not self.sections and not self.reveal and not self.posts and not self.search

    def head(self, resolve: Any) -> list[str]:
        return [
            f'<link rel="stylesheet" href="{resolve("/" + lib.path + css)}">'
            for lib in self.libraries
            for css in lib.css
        ]

    def body(self, resolve: Any) -> list[str]:
        if self.empty:
            return []
        tags = [f'<script src="{resolve("/" + lib.path + js)}"></script>' for lib in self.libraries for js in lib.js]
        tags.append(f'<script src="{resolve("/_ps/ps.js")}"></script>')
        tags += [f'<script src="{resolve("/" + _script_file(key))}"></script>' for key in self.sections]
        tags.append(f'<script src="{resolve("/_ps/start.js")}"></script>')
        if self.reveal:
            tags.append(f'<script src="{resolve("/_ps/reveal.js")}"></script>')
        if self.posts:
            tags.append(f'<script src="{resolve("/_ps/posts.js")}"></script>')
        if self.search:
            tags.append(f'<script src="{resolve("/_ps/search.js")}"></script>')
        return tags


def page_scripts(markup: Iterable[str], library: Library, *, reveal: bool = False) -> PageScripts:
    """The libraries and section scripts a page's HTML needs (found by its `data-ps-script` marks)."""
    markup = list(markup)
    keys: list[str] = []
    for part in markup:
        for key in _MARK.findall(part):
            if key not in keys:
                keys.append(key)
    wanted: list[str] = []
    sections: list[str] = []
    for key in keys:
        variation = _variation(library, key)
        if variation is None:
            continue
        if variation.script:
            sections.append(key)
        wanted += [r for r in variation.requires if r not in wanted]
    if reveal and "motion" not in wanted:
        wanted.append("motion")
    libs = tuple(library.libraries[r] for r in wanted if r in library.libraries)
    posts = any('data-ps-paging="{' in part for part in markup)
    search = any(SEARCH_MARK in part for part in markup)
    return PageScripts(libs, tuple(sections), reveal, posts, search)


def _variation(library: Library, key: str) -> Any:
    cid, _, vid = key.partition("#")
    component = library.get(cid)
    if component is None:
        return None
    return next((v for v in component.variations if v.id == vid), None)


def ps_file(path: str, library: Library) -> tuple[bytes, str] | None:
    """A file under `_ps/` (`path` without that prefix): the runner, a section's script, or a
    library file. None for anything else."""
    if path == "ps.js":
        return RUNNER.encode(), "text/javascript"
    if path == "start.js":
        return START.encode(), "text/javascript"
    if path == "reveal.js":
        return REVEAL.encode(), "text/javascript"
    if path == "posts.js":
        return POSTS.encode(), "text/javascript"
    if path == "search.js":
        return SEARCH.encode(), "text/javascript"
    if path == "shop.js":
        return SHOP.encode(), "text/javascript"
    if path == "visits.js":
        return VISITS.encode(), "text/javascript"
    if path.startswith("sections/") and path.endswith(".js"):
        for component in library.all():
            for v in component.variations:
                key = script_key(component.id, v.id)
                if v.script and _script_file(key) == "_ps/" + path:
                    return section_script(key, v.script).encode(), "text/javascript"
        return None
    m = re.fullmatch(r"lib/([a-z0-9-]+)-([0-9][0-9a-z.\-]*)/([A-Za-z0-9._-]+)", path)
    if m:
        lib = library.libraries.get(m.group(1))
        if lib and lib.version == m.group(2) and m.group(3) in (*lib.js, *lib.css, "LICENSE.txt"):
            mime = (
                "text/css"
                if m.group(3).endswith(".css")
                else "text/plain"
                if m.group(3).endswith(".txt")
                else "text/javascript"
            )
            return (lib.folder / m.group(3)).read_bytes(), mime
    return None


def ps_files(html: str) -> list[str]:
    """The `_ps/…` files a rendered page refers to (for publishing them next to it)."""
    return sorted(
        set(
            re.findall(
                r'_ps/((?:lib|sections)/[A-Za-z0-9._/\-]+|ps\.js|start\.js|reveal\.js|posts\.js|search\.js|shop\.js|visits\.js)"',
                html,
            )
        )
    )


def library_summaries(libraries: Mapping[str, ScriptLibrary]) -> list[dict[str, Any]]:
    return [lib.summary() for lib in libraries.values()]
