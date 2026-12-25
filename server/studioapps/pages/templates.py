"""Templates: installing them (zips from anywhere, and the starters that ship with the app),
checking them, and using them: activating one on a site, starting a site from one, taking pages
from one, and exporting a site as a new one.

A template is a zip holding `template.json`, `screenshot.webp` (or .png/.jpg), an optional
`README.md`, an optional `components/` folder (one JSON file per component) and `assets/` (images,
fonts). One top-level folder in the zip is allowed and ignored, as WordPress does.

Everything in a zip is treated as untrusted: see `extract_zip` for the file checks, `read_template`
for the template.json checks, and `render.safety` for what happens to component HTML and CSS.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import shutil
import sqlite3
import stat
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from PIL import Image, ImageDraw

from .config import Settings
from .db import connect, now, transaction
from .editing import SLUG, Conflict, _unique_slug
from .ids import new_id
from .render.components import (
    COMPONENT_ID,
    VERSION,
    Component,
    ComponentError,
    Library,
    component_json,
    parse_component,
)
from .render.fields import render_markdown, safe_url
from .render.safety import check_css, clean_component_html
from .render.theme import color_sets, normalise_theme
from .site_settings import keep_menu, normalise_globals, normalise_schema

FORMAT = "studiosite/1"
TEMPLATE_ID = re.compile(r"^[a-z0-9]+(?:[.-][a-z0-9]+){1,12}$")
PAGE_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")

MAX_ZIP = 50 * 1024 * 1024
MAX_UNPACKED = 200 * 1024 * 1024
MAX_FILES = 2000
MAX_RATIO = 200  # a file may unpack to at most 200 times its compressed size (zip-bomb guard)
ALLOWED_EXTENSIONS = {".json", ".md", ".txt", ".webp", ".png", ".jpg", ".jpeg", ".gif", ".avif", ".woff2", ".woff"}
SCREENSHOTS = ("screenshot.webp", "screenshot.png", "screenshot.jpg")


class TemplateProblem(ValueError):
    """The template can't be installed. `report` says why (and what else was found)."""

    def __init__(self, report: Report) -> None:
        super().__init__("; ".join(report.errors))
        self.report = report


@dataclass(slots=True)
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, list[str]]:
        return {"errors": self.errors, "warnings": self.warnings, "removed": self.removed}


# --------------------------------------------------------------------------- the zip


def extract_zip(data: bytes, dest: Path, report: Report, extensions: frozenset[str] | None = None) -> None:
    """Unpack a template zip into `dest`, refusing anything unsafe: paths outside the folder,
    links, unknown file types, too many or too big files, and zip bombs."""
    if len(data) > MAX_ZIP:
        report.errors.append("The zip is over 50 MB.")
        return
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        report.errors.append("That isn't a zip file.")
        return
    with archive:
        infos = [i for i in archive.infolist() if not i.is_dir()]
        if len(infos) > MAX_FILES:
            report.errors.append(f"The zip holds more than {MAX_FILES} files.")
            return
        if sum(i.file_size for i in infos) > MAX_UNPACKED:
            report.errors.append("The zip unpacks to more than 200 MB.")
            return
        names = [PurePosixPath(i.filename) for i in infos]
        # One top-level folder is allowed (zip of a folder), and ignored.
        tops = {n.parts[0] for n in names if n.parts}
        strip = len(tops) == 1 and all(len(n.parts) > 1 for n in names)
        for info, name in zip(infos, names, strict=True):
            raw = info.filename
            parts = name.parts[1:] if strip else name.parts
            if (
                not parts
                or raw.startswith(("/", "\\"))
                or "\\" in raw
                or ":" in raw
                or any(p in ("", ".", "..") for p in parts)
            ):
                report.errors.append(f"{raw}: not allowed (the path leaves the template's folder).")
                continue
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                report.errors.append(f"{raw}: links aren't allowed.")
                continue
            rel = PurePosixPath(*parts)
            if rel.name.startswith(".") or "__MACOSX" in parts:
                continue  # Finder and editor leftovers
            if rel.suffix.lower() not in (extensions or ALLOWED_EXTENSIONS):
                report.removed.append(
                    f"{rel}: {rel.suffix or 'files without an extension'} files aren't used by templates"
                )
                continue
            if info.compress_size and info.file_size / info.compress_size > MAX_RATIO and info.file_size > 1_000_000:
                report.errors.append(f"{rel}: unpacks to far more than its size in the zip.")
                continue
            target = dest.joinpath(*rel.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open("wb") as out:
                copied = 0
                while chunk := source.read(1 << 16):
                    copied += len(chunk)
                    if copied > info.file_size or copied > MAX_UNPACKED:
                        report.errors.append(f"{rel}: bigger than the zip says.")
                        break
                    out.write(chunk)


def _check_images(folder: Path, report: Report) -> None:
    """Every image must really be one; anything that isn't is removed."""
    for path in folder.rglob("*"):
        if path.suffix.lower() in {".webp", ".png", ".jpg", ".jpeg", ".gif", ".avif"}:
            try:
                with Image.open(path) as im:
                    im.verify()
            except Exception:
                report.removed.append(f"{path.relative_to(folder)}: not a valid image")
                path.unlink()
        if path.suffix.lower() in {".woff2", ".woff"}:
            head = path.read_bytes()[:4]
            if head not in (b"wOF2", b"wOFF"):
                report.removed.append(f"{path.relative_to(folder)}: not a web font")
                path.unlink()


# --------------------------------------------------------------------------- template.json


def _components(folder: Path, data: dict[str, Any], core: Library, report: Report) -> list[Component]:
    raw: list[Any] = list(data.get("components") or [])
    for path in sorted((folder / "components").glob("*.json")) if (folder / "components").is_dir() else []:
        try:
            raw.append(json.loads(path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, UnicodeDecodeError):
            report.errors.append(f"components/{path.name} isn't valid JSON.")
    out: dict[str, Component] = {}
    for item in raw:
        if not isinstance(item, dict):
            report.errors.append("A component isn't a JSON object.")
            continue
        cid = str(item.get("id", ""))
        if cid.startswith("core/"):
            report.errors.append(f"{cid}: templates can't replace core components; give it your own prefix.")
            continue
        html, removed = clean_component_html(str(item.get("html", "")))
        report.removed += [f"{cid}: {r}" for r in removed]
        css = str(item.get("css", ""))
        problem = check_css(css) if css.strip() else None
        if problem:
            report.removed.append(f"{cid}: its CSS was left out because {problem}")
            css = ""
        variations = item.get("variations")
        if isinstance(variations, list):
            cleaned = []
            for v in variations:
                if not isinstance(v, dict):
                    cleaned.append(v)
                    continue
                v = dict(v)
                vid = f"{cid}.{v.get('id', '?')}"
                # Scripts and libraries from templates wait for packs that can be approved (0.14).
                if v.pop("script", None):
                    report.removed.append(f"{vid}: its script (templates can't bring scripts yet)")
                if v.pop("requires", None):
                    report.removed.append(f"{vid}: the libraries it asked for (templates can't bring scripts yet)")
                if "html" in v:
                    v["html"], removed = clean_component_html(str(v["html"]))
                    report.removed += [f"{vid}: {r}" for r in removed]
                if str(v.get("css", "")).strip() and (problem := check_css(str(v["css"]))):
                    report.removed.append(f"{vid}: its CSS was left out because {problem}")
                    v["css"] = ""
                cleaned.append(v)
            item = item | {"variations": cleaned}
        try:
            component = parse_component(item | {"html": html, "css": css}, "template")
        except ComponentError as exc:
            report.errors.append(str(exc))
            continue
        if component.id in out:
            report.warnings.append(f"{cid} appears twice; the last one is used.")
        out[component.id] = component
    return list(out.values())


def _requires(data: dict[str, Any], core: Library, report: Report) -> list[str]:
    needed = []
    for item in data.get("requires") or []:
        cid = str(item).split("@")[0]
        if not COMPONENT_ID.match(cid):
            report.warnings.append(f"Ignored a requirement that isn't a component id: {item}")
            continue
        if cid.startswith("core/") and core.get(cid) is None:
            report.errors.append(f"This template needs {cid}, which this version of Pages doesn't have.")
        needed.append(str(item))
    return needed


def _collect_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [s for v in value for s in _collect_strings(v)]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _collect_strings(v)]
    return []


def read_template(folder: Path, core: Library, report: Report) -> tuple[dict[str, Any], list[Component]]:
    """Check an unpacked template and return its cleaned template.json and components."""
    try:
        data = json.loads((folder / "template.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        report.errors.append("The zip has no template.json.")
        return {}, []
    except (json.JSONDecodeError, UnicodeDecodeError):
        report.errors.append("template.json isn't valid JSON.")
        return {}, []
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        report.errors.append(f'template.json must say "format": "{FORMAT}".')
        return {}, []

    tid, name, version = str(data.get("id", "")), str(data.get("name", "")).strip(), str(data.get("version", ""))
    if not TEMPLATE_ID.match(tid) or len(tid) > 100:
        report.errors.append('The id should look like "com.example.templates.harbour".')
    if not name:
        report.errors.append("The template needs a name.")
    if not VERSION.match(version):
        report.errors.append('The version should look like "1.0.0".')
    screenshot = next((s for s in SCREENSHOTS if (folder / s).is_file()), None)
    if screenshot is None:
        report.errors.append("The zip needs a screenshot.webp (1200 x 900) to show on its card.")

    components = _components(folder, data, core, report)
    library = core.with_extra(components)
    requires = _requires(data, core, report)

    theme = normalise_theme(data.get("theme"))
    for f in theme["fontFiles"]:
        if not (folder / f["file"]).is_file():
            report.warnings.append(f"The font file {f['file']} is missing; {f['family']} will use a fallback.")
    try:
        schema = normalise_schema(data.get("globalsSchema") or [])
    except Conflict as exc:
        report.warnings.append(f"Site values were left out: {exc}")
        schema = []

    pages, seen_ids, seen_slugs = [], set(), set()
    for raw in data.get("pages") or []:
        if not isinstance(raw, dict):
            continue
        pid, slug = str(raw.get("id", "")), str(raw.get("slug", ""))
        if not PAGE_ID.match(pid) or pid in seen_ids:
            report.errors.append(f"Page {pid!r}: ids are letters, digits, - and _, and unique.")
            continue
        if not SLUG.match(slug) or slug in seen_slugs:
            report.errors.append(f"Page {pid}: the address {slug!r} isn't valid or is used twice.")
            continue
        seen_ids.add(pid)
        seen_slugs.add(slug)
        sections = []
        for s in raw.get("sections") or []:
            if not isinstance(s, dict):
                continue
            component = library.get(str(s.get("component", "")))
            if component is None:
                report.errors.append(f"Page {pid} uses {s.get('component')}, which the template doesn't include.")
                continue
            variant = s.get("variant")
            if variant and variant not in component.variants:
                report.warnings.append(
                    f"Page {pid}: {component.name} has no variant {variant}; using the standard one."
                )
                variant = None
            values = s.get("values") if isinstance(s.get("values"), dict) else {}
            if len(json.dumps(values)) > 256 * 1024:
                report.errors.append(f"Page {pid}: a section holds too much content.")
                continue
            for text in _collect_strings(values):
                if text.startswith("assets/") and not (folder / text).is_file():
                    report.warnings.append(f"Page {pid} refers to {text}, which isn't in the zip.")
            sections.append({"component": component.id, "variant": variant, "values": values})
        title = str(raw.get("title") or pid)[:200]
        seo = raw.get("seo") if isinstance(raw.get("seo"), dict) else {}
        page = {"id": pid, "slug": slug, "title": title, "seo": seo, "sections": sections}
        if raw.get("template"):
            page["template"] = True  # a collection's item page
        elif isinstance(raw.get("design"), dict):
            from .visual import clean_design

            raw_design = raw["design"]
            try:
                page["design"] = clean_design(
                    raw_design.get("project") or {},
                    str(raw_design.get("html") or ""),
                    str(raw_design.get("css") or ""),
                    "",
                )
            except Conflict as exc:
                report.warnings.append(f"{title}: its visual design was left out ({exc}).")
        pages.append(page)
    if not pages:
        report.errors.append("The template has no pages.")

    given = data.get("globals")
    globals_raw: dict[str, Any] = {"siteName": name or "New site", **(given if isinstance(given, dict) else {})}
    try:
        globals_ = normalise_globals(globals_raw, schema, seen_ids)
    except Conflict as exc:
        report.warnings.append(f"The menu was left out: {exc}")
        globals_ = normalise_globals({**globals_raw, "nav": []}, schema, seen_ids)

    author_raw = data.get("author")
    author: dict[str, Any] = author_raw if isinstance(author_raw, dict) else {}
    derived_raw = data.get("derivedFrom")
    derived: dict[str, Any] | None = derived_raw if isinstance(derived_raw, dict) else None
    clean = {
        "format": FORMAT,
        "id": tid,
        "name": name[:80],
        "version": version,
        "author": {"name": str(author.get("name", ""))[:120], "url": safe_url(author.get("url"), allow_relative=False)},
        "license": str(data.get("license", ""))[:60],
        "derivedFrom": {"id": str(derived.get("id", ""))[:100], "version": str(derived.get("version", ""))[:20]}
        if derived
        else None,
        "description": str(data.get("description", ""))[:500],
        "screenshot": screenshot,
        "tags": [str(t)[:24] for t in (data.get("tags") or []) if isinstance(t, str)][:12],
        "requiresPages": str(data.get("requiresPages", ""))[:20],
        "theme": theme,
        "components": [component_json(c) for c in components],
        "requires": requires,
        "globals": globals_,
        "globalsSchema": schema,
        "pages": pages,
        "collections": _read_collections(data, pages, report),
        "darkImages": _read_dark_images(data, folder),
    }
    return clean, components


def _read_dark_images(data: dict[str, Any], folder: Path) -> dict[str, str]:
    """The template's images with a version for dark mode (0.43): both are its own files."""
    given = data.get("darkImages")

    def own(path: Any) -> bool:
        return isinstance(path, str) and path.startswith("assets/") and ".." not in path and (folder / path).is_file()

    return {k: v for k, v in given.items() if own(k) and own(v)} if isinstance(given, dict) else {}


_MEDIA_REF = re.compile(r"(?<![A-Za-z0-9_/.-])media/[A-Za-z0-9][A-Za-z0-9._/-]{0,200}")
_COMPONENT_CLASS = re.compile(r"\bps-c-(core|studio)-([a-z0-9-]+)")

COLLECTION_ID = re.compile(r"^[a-z][a-z0-9_-]{0,40}$")
ITEM_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,78}[a-z0-9])?$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:T[0-9:.]+Z?)?$")
PRESET_NAMES = ("blog", "guides", "releases", "custom")
MAX_ITEMS = 500


def _read_collections(data: dict[str, Any], pages: list[dict[str, Any]], report: Report) -> list[dict[str, Any]]:
    """A template's collections (0.9): each with its fields, its index and item pages, and
    optionally its items. A collection that doesn't check out is left out, with a warning."""
    from .collections import check_definition

    by_id = {p["id"]: p for p in pages}
    out: list[dict[str, Any]] = []
    for raw in data.get("collections") or []:
        if not isinstance(raw, dict):
            continue
        cid = str(raw.get("id", ""))
        label = str(raw.get("name") or cid)[:80]
        index, item_page = by_id.get(str(raw.get("indexPage", ""))), by_id.get(str(raw.get("itemPage", "")))
        problem = ""
        if not COLLECTION_ID.match(cid) or any(c["id"] == cid for c in out):
            problem = "its id should be lowercase letters, digits, - and _, and unique"
        elif index is None or item_page is None or not item_page.get("template"):
            problem = "it needs its index page and its item page (marked as a template) in the template"
        elif index["slug"] != raw.get("path"):
            problem = "its address must be its index page's address"
        else:
            try:
                check_definition(raw.get("fields"), str(raw.get("path")), str(raw.get("sort", "-date")))
            except Conflict as exc:
                problem = str(exc)
        if problem:
            report.warnings.append(f"The collection {label} was left out: {problem}.")
            continue
        assert index is not None and item_page is not None
        items: list[dict[str, Any]] = []
        for it in (raw.get("items") or [])[:MAX_ITEMS]:
            if not isinstance(it, dict) or not isinstance(it.get("values"), dict):
                continue
            slug = str(it.get("slug", ""))
            if not ITEM_SLUG.match(slug) or any(i["slug"] == slug for i in items):
                report.warnings.append(f"{label}: an item with the address {slug!r} was left out.")
                continue
            if len(json.dumps(it["values"])) > 256 * 1024:
                report.warnings.append(f"{label}: the item {slug} holds too much content and was left out.")
                continue
            date = it.get("published_at")
            items.append({
                "slug": slug,
                "status": "published" if it.get("status") == "published" else "draft",
                "published_at": date if isinstance(date, str) and _DATE.match(date) else None,
                "values": it["values"],
            })  # fmt: skip
        preset = raw.get("preset") if raw.get("preset") in PRESET_NAMES else "custom"
        out.append({
            "id": cid, "name": label, "preset": preset, "path": raw["path"], "sort": str(raw.get("sort", "-date")),
            "feed": bool(raw.get("feed")), "fields": raw["fields"], "indexPage": index["id"],
            "itemPage": item_page["id"], "items": items,
        })  # fmt: skip
    return out


# --------------------------------------------------------------------------- installed templates


def templates_dir(settings: Settings) -> Path:
    return settings.data_dir / "templates"


def _folder_name(tid: str) -> str:
    return re.sub(r"[^a-z0-9.-]", "", tid)[:100]


def template_folder(settings: Settings, tid: str) -> Path:
    if not TEMPLATE_ID.match(tid):
        raise LookupError(tid)
    folder = templates_dir(settings) / _folder_name(tid)
    if not (folder / "template.json").is_file():
        raise LookupError(tid)
    return folder


def load(settings: Settings, tid: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((template_folder(settings, tid) / "template.json").read_text(encoding="utf-8"))
    return data


def library_for(settings: Settings, tid: str, core: Library) -> Library:
    return core.with_extra(parse_component(c, "template") for c in load(settings, tid)["components"])


def _install_checked(settings: Settings, staging: Path, core: Library, source: str, report: Report) -> dict[str, Any]:
    _check_images(staging, report)
    clean, _ = read_template(staging, core, report)
    if report.errors:
        raise TemplateProblem(report)
    (staging / "template.json").write_text(json.dumps(clean, indent=2, ensure_ascii=False), encoding="utf-8")
    shutil.rmtree(staging / "components", ignore_errors=True)  # now inside template.json, checked
    final = templates_dir(settings) / _folder_name(clean["id"])
    conn = connect(settings.main_database)
    try:
        previous = conn.execute("SELECT version FROM templates WHERE id = ?", (clean["id"],)).fetchone()
        if previous:
            report.warnings.append(f"Replaced version {previous['version']} with {clean['version']}.")
        if final.exists():
            shutil.rmtree(final)
        staging.rename(final)
        with transaction(conn):
            conn.execute(
                "INSERT INTO templates (id, version, name, author, description, tags, source, folder, installed_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET version = excluded.version,"
                " name = excluded.name, author = excluded.author, description = excluded.description,"
                " tags = excluded.tags, source = excluded.source, folder = excluded.folder,"
                " installed_at = excluded.installed_at",
                (clean["id"], clean["version"], clean["name"], clean["author"]["name"], clean["description"],
                 json.dumps(clean["tags"]), source, final.name, now()),
            )  # fmt: skip
    finally:
        conn.close()
    return clean


def _staging(settings: Settings) -> Path:
    path = templates_dir(settings) / f".incoming-{new_id('t', 8)}"
    path.mkdir(parents=True)
    return path


def install_zip(settings: Settings, data: bytes, core: Library) -> tuple[dict[str, Any], Report]:
    report = Report()
    staging = _staging(settings)
    try:
        extract_zip(data, staging, report)
        if report.errors:
            raise TemplateProblem(report)
        clean = _install_checked(settings, staging, core, "upload", report)
        return clean, report
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def install_folder(settings: Settings, folder: Path, core: Library, source: str = "starter") -> dict[str, Any]:
    """Install an unpacked template (the starters), with the same checks as a zip."""
    report = Report()
    staging = _staging(settings)
    try:
        shutil.copytree(folder, staging, dirs_exist_ok=True)
        return _install_checked(settings, staging, core, source, report)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def register_starters(settings: Settings, core: Library) -> list[str]:
    """Install (or update) the starter templates that ship with the app."""
    installed = []
    conn = connect(settings.main_database)
    try:
        current = {r["id"]: r["version"] for r in conn.execute("SELECT id, version FROM templates")}
    finally:
        conn.close()
    for folder in sorted(settings.starters_dir.glob("*/template.json")) if settings.starters_dir.is_dir() else []:
        data = json.loads(folder.read_text(encoding="utf-8"))
        if current.get(data.get("id")) != data.get("version"):
            installed.append(install_folder(settings, folder.parent, core)["id"])
    return installed


def list_installed(settings: Settings) -> list[dict[str, Any]]:
    conn = connect(settings.main_database)
    try:
        rows = conn.execute("SELECT * FROM templates ORDER BY name COLLATE NOCASE").fetchall()
    finally:
        conn.close()
    return [
        {"id": r["id"], "version": r["version"], "name": r["name"], "author": r["author"],
         "description": r["description"], "tags": json.loads(r["tags"]), "source": r["source"],
         "installed_at": r["installed_at"]}
        for r in rows
    ]  # fmt: skip


def details(settings: Settings, tid: str, core: Library) -> dict[str, Any]:
    data = load(settings, tid)
    folder = template_folder(settings, tid)
    readme = (folder / "README.md").read_text(encoding="utf-8")[:50_000] if (folder / "README.md").is_file() else ""
    library = library_for(settings, tid, core)
    used = sorted({s["component"] for p in data["pages"] for s in p["sections"]})
    return {
        "id": data["id"], "name": data["name"], "version": data["version"], "author": data["author"],
        "license": data["license"], "description": data["description"], "tags": data["tags"],
        "derivedFrom": data["derivedFrom"], "readme_html": str(render_markdown(readme)),
        "pages": [{"id": p["id"], "title": p["title"], "slug": p["slug"], "sections": len(p["sections"])}
                  for p in data["pages"]],
        "components": [{"id": c, "name": (library.get(c).name if library.get(c) else c),  # type: ignore[union-attr]
                        "own": not c.startswith("core/")} for c in used],
        "fonts": sorted({f["family"] for f in data["theme"]["fontFiles"]}),
    }  # fmt: skip


def screenshot_path(settings: Settings, tid: str) -> Path:
    folder = template_folder(settings, tid)
    return folder / str(load(settings, tid)["screenshot"])


def uninstall(settings: Settings, tid: str) -> None:
    folder = template_folder(settings, tid)
    conn = connect(settings.main_database)
    try:
        sites = [r["id"] for r in conn.execute("SELECT id FROM sites")]
    finally:
        conn.close()
    from .db import site_database

    for site_id in sites:
        site_conn = connect(site_database(settings, site_id))
        try:
            active = site_conn.execute("SELECT template_id FROM site").fetchone()
        finally:
            site_conn.close()
        if active and active["template_id"] == tid:
            raise Conflict("A site is using this template. Activate another one there first.")
    shutil.rmtree(folder)
    conn = connect(settings.main_database)
    try:
        with transaction(conn):
            conn.execute("DELETE FROM templates WHERE id = ?", (tid,))
    finally:
        conn.close()


# --------------------------------------------------------------------------- using a template on a site


def site_components(conn: sqlite3.Connection) -> list[Component]:
    out = []
    for row in conn.execute("SELECT definition, source FROM components ORDER BY id, version"):
        try:
            out.append(parse_component(json.loads(row["definition"]), row["source"]))
        except (ComponentError, json.JSONDecodeError):
            continue
    return out


def site_packs(conn: sqlite3.Connection, core: Library) -> list[Any]:
    """The section packs the site hasn't turned off."""
    row = conn.execute("SELECT settings FROM site").fetchone()
    off = set(json.loads((row[0] if row else None) or "{}").get("packs_off") or [])
    return [p for pid, p in (core.packs or {}).items() if pid not in off]


def site_library(conn: sqlite3.Connection, core: Library) -> Library:
    """The components a site can use: the core library, the section packs it hasn't turned off,
    and the components its templates brought."""
    if core.packs:
        row = conn.execute("SELECT settings FROM site").fetchone()
        off = set(json.loads((row[0] if row else None) or "{}").get("packs_off") or [])
        core = core.with_packs(p for pid, p in core.packs.items() if pid not in off)
    return core.with_extra(site_components(conn))


def store_components(conn: sqlite3.Connection, components: list[dict[str, Any]]) -> None:
    """Keep a template's components in the site (replacing older copies of the same id), so its
    sections keep working whatever is activated later."""
    for c in components:
        conn.execute("DELETE FROM components WHERE id = ?", (c["id"],))
        conn.execute(
            "INSERT INTO components (id, version, source, definition) VALUES (?, ?, 'template', ?)",
            (c["id"], c["version"], json.dumps(c, ensure_ascii=False)),
        )


def copy_assets(template: Path, site_assets: Path) -> None:
    if (template / "assets").is_dir():
        shutil.copytree(template / "assets", site_assets, dirs_exist_ok=True)


def activation_plan(conn: sqlite3.Connection, settings: Settings, tid: str, core: Library) -> dict[str, Any]:
    """What activating would mean for this site: its pages and content stay; sections whose
    component the new template doesn't have keep working with the component they use now (styled
    by the new theme), and can be switched to one of the new template's components instead."""
    new_lib = library_for(settings, tid, core)
    current = site_library(conn, core)
    rows = conn.execute(
        "SELECT s.component_id, COUNT(*) AS n, GROUP_CONCAT(DISTINCT p.title) AS pages"
        " FROM sections s JOIN pages p ON p.id = s.page_id GROUP BY s.component_id"
    ).fetchall()
    keep, choices = [], []
    for row in rows:
        cid = row["component_id"]
        known = current.get(cid) or new_lib.get(cid)
        entry: dict[str, Any] = {"component": cid, "name": known.name if known else cid,
                                 "sections": row["n"], "pages": (row["pages"] or "").split(",")}  # fmt: skip
        if new_lib.get(cid) is not None:
            keep.append(entry)
            continue
        component = current.get(cid)
        same_category = [c for c in new_lib.all() if component and c.category == component.category]
        entry["options"] = [{"id": c.id, "name": c.name} for c in same_category or new_lib.all()]
        entry["installed"] = component is not None
        choices.append(entry)
    return {"template": tid, "keep": keep, "choices": choices}


def activate(conn: sqlite3.Connection, settings: Settings, site_id: str, tid: str, mapping: dict[str, str],
             core: Library) -> None:  # fmt: skip
    from .media import add_dark_images
    from .sites import assets_dir

    data = load(settings, tid)
    new_lib = library_for(settings, tid, core)
    for new in mapping.values():
        if new and new_lib.get(new) is None:
            raise Conflict(f"{new} isn't part of this template.")
    copy_assets(template_folder(settings, tid), assets_dir(settings, site_id))
    with transaction(conn):
        store_components(conn, data["components"])
        add_dark_images(conn, data.get("darkImages") or {})
        for old, new in mapping.items():
            if new:
                version = new_lib.get(new).version  # type: ignore[union-attr]
                conn.execute(
                    "UPDATE sections SET component_id = ?, component_version = ?, variant = NULL"
                    " WHERE component_id = ?",
                    (new, version, old),
                )
        conn.execute(
            "UPDATE site SET theme = ?, template_id = ?, template_version = ?, updated_at = ?",
            (json.dumps(data["theme"]), data["id"], data["version"], now()),
        )


def import_pages(
    conn: sqlite3.Connection, settings: Settings, site_id: str, tid: str, page_ids: list[str]
) -> list[str]:
    """Add some of a template's pages to a site (new ids; addresses made unique)."""
    from .media import add_dark_images
    from .sites import assets_dir

    data = load(settings, tid)
    wanted = [p for p in data["pages"] if p["id"] in set(page_ids)]
    if not wanted:
        raise Conflict("Choose at least one page.")
    copy_assets(template_folder(settings, tid), assets_dir(settings, site_id))
    created = []
    with transaction(conn):
        store_components(conn, data["components"])
        add_dark_images(conn, data.get("darkImages") or {})
        sort = conn.execute("SELECT COALESCE(MAX(sort), -1) + 1 FROM pages").fetchone()[0]
        for page in wanted:
            page_id = new_id("pg", 10)
            conn.execute(
                "INSERT INTO pages (id, slug, title, seo, sort, status, updated_at) VALUES (?, ?, ?, ?, ?, 'draft', ?)",
                (page_id, _unique_slug(conn, page["slug"] if page["slug"] != "/" else "/home"), page["title"],
                 json.dumps(page["seo"]), sort, now()),
            )  # fmt: skip
            for i, s in enumerate(page["sections"]):
                conn.execute(
                    'INSERT INTO sections (id, page_id, component_id, "values", variant, sort)'
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (new_id("sec"), page_id, s["component"], json.dumps(s["values"]), s["variant"], i),
                )
            sort += 1
            created.append(page_id)
    return created


# --------------------------------------------------------------------------- export


def _screenshot(name: str, theme: dict[str, Any]) -> bytes:
    """A simple card for an exported template (replace it with a real screenshot if you like)."""
    colors = color_sets(theme)["lightAll"]
    image = Image.new("RGB", (1200, 900), colors["bg"])
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, 1200, 90], fill=colors["text"])
    draw.rounded_rectangle([90, 260, 690, 310], radius=12, fill=colors["text"])
    draw.rounded_rectangle([90, 340, 560, 380], radius=10, fill=colors["muted"])
    draw.rounded_rectangle([90, 420, 300, 480], radius=14, fill=colors["accent"])
    draw.rounded_rectangle([740, 220, 1110, 560], radius=24, fill=colors["accent"])
    for i in range(3):
        draw.rounded_rectangle([90 + i * 350, 640, 390 + i * 350, 820], radius=18, outline=colors["muted"], width=3)
    with contextlib.suppress(OSError):
        draw.text((90, 30), name[:40], fill=colors["bg"])
    out = io.BytesIO()
    image.save(out, "WEBP", quality=85)
    return out.getvalue()


def export_site(
    conn: sqlite3.Connection,
    settings: Settings,
    site_id: str,
    core: Library,
    *,
    name: str,
    template_id: str,
    version: str,
    description: str,
    author: str,
    license_: str,
    page_ids: list[str] | None,
    with_content: bool,
) -> tuple[bytes, str]:
    """The site as a template zip, and its file name."""
    from .media import dark_images
    from .sites import assets_dir, media_dir

    if not TEMPLATE_ID.match(template_id):
        raise Conflict('The id should look like "com.example.templates.harbour".')
    if not VERSION.match(version):
        raise Conflict('The version should look like "1.0.0".')
    if not name.strip():
        raise Conflict("The template needs a name.")
    site = conn.execute("SELECT * FROM site").fetchone()
    theme = normalise_theme(json.loads(site["theme"] or "{}"))
    globals_ = json.loads(site["globals"] or "{}")
    schema = json.loads(site["settings"] or "{}").get("globals_schema") or []
    library = site_library(conn, core)
    pages = conn.execute("SELECT * FROM pages ORDER BY sort").fetchall()
    if page_ids:
        pages = [p for p in pages if p["id"] in set(page_ids)]
    if not pages:
        raise Conflict("Choose at least one page.")

    media_files: dict[str, str] = {}  # media/… → assets/media/…

    def portable(value: Any) -> Any:
        if isinstance(value, str) and value.startswith("media/"):
            target = f"assets/{value}"
            media_files[value] = target
            return target
        if isinstance(value, list):
            return [portable(v) for v in value]
        if isinstance(value, dict):
            return {k: portable(v) for k, v in value.items()}
        return value

    def portable_text(text: str) -> str:
        """Library images inside a visual page's HTML, CSS and project, as the template's assets."""

        def move(match: re.Match[str]) -> str:
            media_files[match.group(0)] = f"assets/{match.group(0)}"
            return f"assets/{match.group(0)}"

        return _MEDIA_REF.sub(move, text)

    theme = portable(theme)  # the brand's logo files travel with the template

    used: set[str] = set()
    out_pages = []
    for page in pages:
        rows = conn.execute(
            'SELECT component_id, "values", variant FROM sections WHERE page_id = ? ORDER BY sort', (page["id"],)
        ).fetchall()
        sections = []
        for r in rows:
            used.add(r["component_id"])
            values = portable(json.loads(r["values"] or "{}")) if with_content else {}
            sections.append({"component": r["component_id"], "variant": r["variant"], "values": values})
        seo = json.loads(page["seo"] or "{}") if with_content else {}
        out_page: dict[str, Any] = {
            "id": page["id"], "slug": page["slug"], "title": page["title"], "seo": seo, "sections": sections,
        }  # fmt: skip
        if page["is_item_template"]:
            out_page["template"] = True
        if page["design"] and with_content:
            from .visual import to_sections

            design = json.loads(page["design"])
            for piece in to_sections(design):
                if "/" in piece.component_id and not piece.component_id.startswith("ps/"):
                    used.add(piece.component_id)
            used.update(f"{a}/{b}" for a, b in _COMPONENT_CLASS.findall(design.get("html", "")))
            out_page["design"] = json.loads(portable_text(json.dumps(design)))
        out_pages.append(out_page)
    kept_ids = {p["id"] for p in out_pages}
    out_collections = []
    for row in conn.execute("SELECT id, name, definition FROM collections ORDER BY name").fetchall():
        definition = json.loads(row["definition"] or "{}")
        if definition.get("indexPage") not in kept_ids or definition.get("itemPage") not in kept_ids:
            continue
        items = []
        if with_content:
            items = [
                {"slug": r["slug"], "status": r["status"], "published_at": r["published_at"],
                 "values": portable(json.loads(r["values"] or "{}"))}
                for r in conn.execute(
                    'SELECT slug, status, published_at, "values" FROM items WHERE collection_id = ? ORDER BY published_at',
                    (row["id"],),
                )
            ]  # fmt: skip
        out_collections.append({
            "id": row["id"], "name": row["name"], "preset": definition.get("preset", "custom"),
            "path": definition.get("path"), "sort": definition.get("sort", "-date"), "feed": bool(definition.get("feed")),
            "fields": definition.get("fields", []), "indexPage": definition["indexPage"],
            "itemPage": definition["itemPage"], "items": items,
        })  # fmt: skip
    nav = keep_menu(globals_.get("nav"), lambda n: not n.get("page") or n["page"] in kept_ids)
    out_globals = {
        "siteName": globals_.get("siteName", name),
        "description": globals_.get("description", ""),
        "nav": nav,
    }
    if with_content:
        out_globals |= {f["key"]: globals_.get(f["key"]) for f in schema}
    # Dark versions of the images that go along (the template's own files always do).
    dark = {
        portable(image): portable(other)
        for image, other in dark_images(conn).items()
        if (image in media_files or image.startswith("assets/")) and not other.startswith("http")
    }
    own = [c for cid in sorted(used) if (c := library.get(cid)) is not None and c.source != "core"]
    template = {
        "format": FORMAT,
        "id": template_id,
        "name": name.strip()[:80],
        "version": version,
        "author": {"name": author[:120], "url": ""},
        "license": license_[:60],
        "derivedFrom": {"id": site["template_id"], "version": site["template_version"]}
        if site["template_id"]
        else None,
        "description": description[:500],
        "screenshot": "screenshot.webp",
        "tags": [],
        "requiresPages": ">=0.4.0",
        "theme": theme,
        "components": [component_json(c) for c in own],
        "requires": sorted(f"{cid}@^{c.version.split('.')[0]}" for cid in used if (c := core.get(cid)) is not None),
        "globals": out_globals,
        "globalsSchema": schema,
        "pages": out_pages,
        "collections": out_collections,
        "darkImages": dark,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("template.json", json.dumps(template, indent=2, ensure_ascii=False))
        zf.writestr("screenshot.webp", _screenshot(name, theme))
        zf.writestr(
            "README.md",
            f"# {name.strip()}\n\n{description.strip()}\n\nExported from Pages on {now()[:10]}"
            f" ({'with content' if with_content else 'structure only'}).\n",
        )
        assets = assets_dir(settings, site_id)
        for path in sorted(assets.rglob("*")) if assets.is_dir() else []:
            if path.is_file() and path.suffix.lower() in ALLOWED_EXTENSIONS:
                zf.write(path, f"assets/{path.relative_to(assets).as_posix()}")
        media = media_dir(settings, site_id)
        for source, target in sorted(media_files.items()):
            file = media / source.removeprefix("media/")
            if file.is_file():
                zf.write(file, target)
    return buffer.getvalue(), f"{template_id}-{version}.zip"
