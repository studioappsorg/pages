"""Section packs: new section types and new layouts for existing ones, shared as zips.

A pack is a zip in the same layout as `core-sections/`:

    pack.json                     format "studiopack/1", id, name, version, author, licence, description
    team/type.json                a new section type (its id has the pack's own prefix, e.g. acme/team)
    team/section.html, …css
    team/variations/<id>/…        as in core-sections (variation.json, section.html/css/js)
    hero-extras/type.json         {"extends": "core/hero"}: more layouts for an existing type
    hero-extras/variations/<id>/…

Packs are installed once for the whole install and are on for every site; a site can turn one off
(Library → Packs). Installing is two steps: the upload is checked and shown for review (what it
adds, what was left out and why, and which layouts run scripts), then installed. Scripts and the
libraries they need are kept only when the owner approves them; otherwise they're left out and the
layouts still work without them.

Checks, as for templates, plus the **brand rule**: a layout's CSS may only use the brand's colours,
fonts and sizes (`var(--ps-…)`), never fixed ones, so it follows any site's brand. A layout that
breaks it is left out, with the lines at fault listed. Uploading a newer version of an installed
pack is reviewed the same way and replaces it when installed.
"""

from __future__ import annotations

import io
import json
import re
import secrets
import shutil
import zipfile
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import Settings
from .render.components import (
    COMPONENT_ID,
    Component,
    ComponentError,
    Library,
    Variation,
    parse_component,
    read_type_folder,
)
from .render.fields import FIELD_TYPES
from .render.safety import check_css, clean_component_html
from .templates import TEMPLATE_ID, Report, extract_zip

FORMAT = "studiopack/1"
_VERSION = re.compile(r"^\d+\.\d+\.\d+$")
_RESERVED = ("core/", "studio/")
OWN_PACK = "local.your-sections"
"""The pack the section builder writes (own_sections.py): read last, never uploaded."""
PACK_EXTENSIONS = frozenset({".json", ".html", ".css", ".js", ".md", ".txt"})


class PackProblem(ValueError):
    def __init__(self, report: Report) -> None:
        super().__init__("; ".join(report.errors))
        self.report = report


@dataclass(frozen=True, slots=True)
class Pack:
    id: str
    name: str
    version: str
    author: str
    license: str
    description: str
    scripts: bool  # its scripts were approved (and kept)
    installed: str
    types: tuple[Component, ...] = ()
    additions: dict[str, tuple[Variation, ...]] = field(default_factory=dict)
    field_types: tuple[dict[str, Any], ...] = ()  # pack.json fieldTypes: named, ready-made fields
    hooks: tuple[dict[str, Any], ...] = ()  # pack.json hooks: hooks ready to fill in (hooks.py)

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id, "name": self.name, "version": self.version, "author": self.author,
            "license": self.license, "description": self.description, "scripts": self.scripts,
            "installed": self.installed,
            "types": [{"id": c.id, "name": c.name, "variations": [v.name for v in c.variations]} for c in self.types],
            "additions": [{"type": t, "variations": [v.name for v in vs]} for t, vs in self.additions.items()],
            "fieldTypes": [{"id": f["id"], "base": f["type"]} for f in self.field_types],
            "hooks": [{"id": h["id"], "name": h["name"], "event": h["event"]} for h in self.hooks],
        }  # fmt: skip


# --------------------------------------------------------------------------- the brand rule

_COLOR_PROP = re.compile(
    r"^(?:color|background(?:-color|-image)?|border(?:-(?:top|right|bottom|left|block|inline))?(?:-color)?|"
    r"outline(?:-color)?|fill|stroke|text-decoration(?:-color)?|caret-color|accent-color|column-rule(?:-color)?)$"
)
_NAMED = frozenset(
    [
        "aliceblue",
        "antiquewhite",
        "aqua",
        "aquamarine",
        "azure",
        "beige",
        "bisque",
        "black",
        "blanchedalmond",
        "blue",
        "blueviolet",
        "brown",
        "burlywood",
        "cadetblue",
        "chartreuse",
        "chocolate",
        "coral",
        "cornflowerblue",
        "cornsilk",
        "crimson",
        "cyan",
        "darkblue",
        "darkcyan",
        "darkgoldenrod",
        "darkgray",
        "darkgreen",
        "darkgrey",
        "darkkhaki",
        "darkmagenta",
        "darkolivegreen",
        "darkorange",
        "darkorchid",
        "darkred",
        "darksalmon",
        "darkseagreen",
        "darkslateblue",
        "darkslategray",
        "darkslategrey",
        "darkturquoise",
        "darkviolet",
        "deeppink",
        "deepskyblue",
        "dimgray",
        "dimgrey",
        "dodgerblue",
        "firebrick",
        "floralwhite",
        "forestgreen",
        "fuchsia",
        "gainsboro",
        "ghostwhite",
        "gold",
        "goldenrod",
        "gray",
        "green",
        "greenyellow",
        "grey",
        "honeydew",
        "hotpink",
        "indianred",
        "indigo",
        "ivory",
        "khaki",
        "lavender",
        "lavenderblush",
        "lawngreen",
        "lemonchiffon",
        "lightblue",
        "lightcoral",
        "lightcyan",
        "lightgoldenrodyellow",
        "lightgray",
        "lightgreen",
        "lightgrey",
        "lightpink",
        "lightsalmon",
        "lightseagreen",
        "lightskyblue",
        "lightslategray",
        "lightslategrey",
        "lightsteelblue",
        "lightyellow",
        "lime",
        "limegreen",
        "linen",
        "magenta",
        "maroon",
        "mediumaquamarine",
        "mediumblue",
        "mediumorchid",
        "mediumpurple",
        "mediumseagreen",
        "mediumslateblue",
        "mediumspringgreen",
        "mediumturquoise",
        "mediumvioletred",
        "midnightblue",
        "mintcream",
        "mistyrose",
        "moccasin",
        "navajowhite",
        "navy",
        "oldlace",
        "olive",
        "olivedrab",
        "orange",
        "orangered",
        "orchid",
        "palegoldenrod",
        "palegreen",
        "paleturquoise",
        "palevioletred",
        "papayawhip",
        "peachpuff",
        "peru",
        "pink",
        "plum",
        "powderblue",
        "purple",
        "rebeccapurple",
        "red",
        "rosybrown",
        "royalblue",
        "saddlebrown",
        "salmon",
        "sandybrown",
        "seagreen",
        "seashell",
        "sienna",
        "silver",
        "skyblue",
        "slateblue",
        "slategray",
        "slategrey",
        "snow",
        "springgreen",
        "steelblue",
        "tan",
        "teal",
        "thistle",
        "tomato",
        "turquoise",
        "violet",
        "wheat",
        "white",
        "whitesmoke",
        "yellow",
        "yellowgreen",
    ]
)
_COLOR_FN = re.compile(r"\b(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(", re.IGNORECASE)
_HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
_DECL = re.compile(r"([a-z-]+)\s*:\s*([^;{}]+)")
_BLACK_SHADOW = re.compile(r"\(\s*0\s*,?\s+0\s*,?\s+0|\(\s*0\s*,\s*0\s*,\s*0")


def brand_problems(css: str) -> list[str]:
    """Where CSS uses a fixed colour, font or font size instead of the brand's: "line 3: color: a
    fixed colour (#ff0000)". Black shadows (rgb(0 0 0 / .2)) are allowed; so are monospace fonts
    for code."""
    problems: list[str] = []
    for n, line in enumerate(css.split("\n"), 1):
        for prop, raw in _DECL.findall(line):
            if prop.startswith("--"):
                continue
            value = raw.strip()
            low = value.lower()
            shadow = prop in ("box-shadow", "text-shadow", "filter")
            if m := _HEX.search(value):
                problems.append(f"line {n}: {prop}: a fixed colour ({m.group(0)})")
            for fn in _COLOR_FN.finditer(value):
                if shadow and fn.group(1).lower() in ("rgb", "rgba", "hsl", "hsla") and _BLACK_SHADOW.search(value):
                    continue
                problems.append(f"line {n}: {prop}: a fixed colour ({fn.group(1)}())")
            if _COLOR_PROP.match(prop):
                for word in re.findall(r"(?<![\w-])([a-z]+)(?![\w-])", low):
                    if word in _NAMED:
                        problems.append(f"line {n}: {prop}: a fixed colour ({word})")
            mono = low.rstrip().endswith("monospace")
            if (
                prop == "font-family"
                and not low.startswith("var(")
                and low not in ("inherit", "initial", "unset")
                and not mono
            ):
                problems.append(f"line {n}: font-family: use var(--ps-font-heading) or var(--ps-font-body)")
            if (
                prop == "font"
                and low not in ("inherit", "initial", "unset")
                and "var(--ps-font" not in low
                and not mono
            ):
                problems.append(f"line {n}: font: use the brand's fonts (var(--ps-font-…))")
            if prop == "font-size" and re.search(r"\d(?:px|pt)\b", low):
                problems.append(f"line {n}: font-size: use var(--ps-step-…), em or rem, not px or pt")
    return problems


# --------------------------------------------------------------------------- reading a pack


def packs_dir(settings: Settings) -> Path:
    return settings.data_dir / "packs"


def _meta(folder: Path, report: Report) -> dict[str, Any]:
    try:
        data = json.loads((folder / "pack.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        report.errors.append("The zip needs a pack.json at the top.")
        return {}
    if not isinstance(data, dict):
        report.errors.append("pack.json must be a JSON object.")
        return {}
    if data.get("format") != FORMAT:
        report.errors.append(f'pack.json: format should be "{FORMAT}".')
    pid = str(data.get("id", ""))
    if not TEMPLATE_ID.match(pid) or len(pid) > 100:
        report.errors.append(f"pack.json: id {pid!r} should look like com.example.packs.cards.")
    if not _VERSION.match(str(data.get("version", ""))):
        report.errors.append("pack.json: version should look like 1.0.0.")
    raw_author = data.get("author")
    author: dict[str, Any] = raw_author if isinstance(raw_author, dict) else {"name": str(raw_author or "")}
    return {
        "id": pid, "version": str(data.get("version", "")), "name": str(data.get("name") or pid)[:80],
        "author": str(author.get("name", ""))[:120], "license": str(data.get("license", ""))[:60],
        "description": str(data.get("description", ""))[:500],
        "fieldTypes": _field_types(data.get("fieldTypes"), report),
        "hooks": _hook_presets(pid, data.get("hooks"), report),
    }  # fmt: skip


_FIELD_TYPE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}/[a-z0-9][a-z0-9-]{0,39}$")
_FIELD_TYPE_BASES = frozenset({"text", "markdown", "number", "toggle", "select", "link", "image", "date", "color"})
_FIELD_TYPE_KEYS = frozenset({"options", "default", "help", "multiline", "min", "max", "step", "placeholder", "label"})


def _field_types(raw: Any, report: Report) -> list[dict[str, Any]]:
    """pack.json `fieldTypes`: ready-made fields its section types can use by name, e.g.
    `{"id": "astro/sign", "base": "select", "options": ["Aries", …]}` then `"type": "astro/sign"`.
    They're filled in when the pack is read, so a field type is never more than a field."""
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > 30:
        report.errors.append("pack.json: fieldTypes should be a list (up to 30).")
        return []
    found: list[dict[str, Any]] = []
    for i, ft in enumerate(raw):
        if not isinstance(ft, dict) or not _FIELD_TYPE_ID.match(str(ft.get("id", ""))):
            report.errors.append(f"pack.json: fieldTypes[{i}] needs an id like acme/sign.")
            continue
        base = str(ft.get("base", ""))
        if base not in _FIELD_TYPE_BASES or base not in FIELD_TYPES:
            report.errors.append(f"pack.json: {ft['id']} needs a base, one of {', '.join(sorted(_FIELD_TYPE_BASES))}.")
            continue
        extra = sorted(set(ft) - _FIELD_TYPE_KEYS - {"id", "base"})
        if extra:
            report.warnings.append(f"pack.json: {ft['id']}: {', '.join(extra)} left out (not a field setting).")
        found.append({"id": ft["id"], "type": base, **{k: v for k, v in ft.items() if k in _FIELD_TYPE_KEYS}})
    return found


def _hook_presets(pack_id: str, raw: Any, report: Report) -> list[dict[str, Any]]:
    """pack.json `hooks`: hooks the pack offers ready to fill in, like "copy the site to my host":
    `{"id": "copy", "name": "…", "event": "published", "url": "https://…", "description": "…"}`."""
    from .hooks import EVENTS

    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > 10:
        report.errors.append("pack.json: hooks should be a list (up to 10).")
        return []
    found: list[dict[str, Any]] = []
    for i, h in enumerate(raw):
        hid = str(h.get("id", "")) if isinstance(h, dict) else ""
        if not isinstance(h, dict) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", hid) or not h.get("name"):
            report.errors.append(f"pack.json: hooks[{i}] needs an id (letters, digits, -) and a name.")
            continue
        if h.get("event") not in EVENTS:
            report.errors.append(f"pack.json: hook {hid}: event should be one of {', '.join(EVENTS)}.")
            continue
        url = str(h.get("url") or "")
        if url and not url.startswith("https://"):
            report.errors.append(f"pack.json: hook {hid}: its address must start https://.")
            continue
        found.append({
            "id": f"{pack_id}:{hid}", "name": str(h["name"])[:80], "event": h["event"], "url": url[:500],
            "description": str(h.get("description") or "")[:300], "help": str(h.get("help") or "")[:300],
        })  # fmt: skip
    return found


def _use_field_types(fields: Any, types: dict[str, dict[str, Any]]) -> Any:
    """Fields with the pack's own field types filled in (their settings, then the field's own)."""
    if not isinstance(fields, list):
        return fields
    out = []
    for f in fields:
        if isinstance(f, dict) and f.get("type") in types:
            preset = types[f["type"]]
            f = {**{k: v for k, v in preset.items() if k != "id"}, **{k: v for k, v in f.items() if k != "type"},
                 "type": preset["type"], "fieldType": preset["id"]}  # fmt: skip
        if isinstance(f, dict) and f.get("type") == "list":
            f = {**f, "fields": _use_field_types(f.get("fields"), types)}
        out.append(f)
    return out


def _clean_variations(raw: dict[str, Any], where: str, report: Report, *, scripts: bool, known: Library) -> None:
    """Clean a type folder's variations in place: HTML, CSS (safety and the brand rule), scripts."""
    kept = []
    for v in raw.get("variations", []):
        vid = f"{where}.{v.get('id', '?')}"
        if "html" in v:
            v["html"], removed = clean_component_html(str(v["html"]), scripting=scripts)
            report.removed += [f"{vid}: {r}" for r in removed]
        css = str(v.get("css", ""))
        if css.strip():
            if problem := check_css(css):
                report.removed.append(f"{vid}: left out, its CSS {problem.replace('the template', 'the pack')}")
                continue
            if problems := brand_problems(css):
                report.removed.append(f"{vid}: left out, it doesn't follow the brand ({'; '.join(problems[:6])})")
                continue
        missing = [r for r in v.get("requires", []) if r not in known.libraries]
        if missing:
            report.removed.append(f"{vid}: left out, it needs libraries Pages doesn't have ({', '.join(missing)})")
            continue
        if not scripts:
            if v.pop("script", None):
                report.removed.append(f"{vid}: its script (not approved)")
            if v.pop("requires", None):
                report.removed.append(f"{vid}: the libraries it uses (not approved)")
        kept.append(v)
    raw["variations"] = kept


def scripts_in(folder: Path) -> list[dict[str, Any]]:
    """The layouts in an unpacked pack that run JavaScript, and the libraries they use."""
    out = []
    for meta in sorted(folder.glob("*/variations/*/variation.json")):
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            continue
        js = meta.parent / "section.js"
        requires = data.get("requires", []) if isinstance(data, dict) else []
        alpine = (meta.parent / "section.html").is_file() and bool(
            re.search(
                r"\s(?:x-[a-z]|@[a-z]|:[a-z])",
                (meta.parent / "section.html").read_text(encoding="utf-8", errors="replace"),
            )
        )
        if js.is_file() or requires or alpine:
            out.append({
                "layout": f"{meta.parent.parent.parent.name}/{meta.parent.name}",
                "name": str(data.get("name") or meta.parent.name) if isinstance(data, dict) else meta.parent.name,
                "requires": [str(r) for r in requires] if isinstance(requires, list) else [],
                "script": js.read_text(encoding="utf-8", errors="replace")[:4000] if js.is_file() else "",
            })  # fmt: skip
    return out


def read_pack(folder: Path, core: Library, report: Report, *, scripts: bool) -> Pack | None:
    meta = _meta(folder, report)
    if report.errors:
        return None
    source = f"pack:{meta['id']}"
    own_types = {f["id"]: f for f in meta["fieldTypes"]}
    types: list[Component] = []
    additions: dict[str, list[Variation]] = {}
    for sub in sorted(p for p in folder.iterdir() if p.is_dir() and (p / "type.json").is_file()):
        try:
            raw = read_type_folder(sub) if (sub / "variations").is_dir() else {}
            head = json.loads((sub / "type.json").read_text(encoding="utf-8"))
        except (ComponentError, OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            report.errors.append(f"{sub.name}: {exc}")
            continue
        if own_types:
            raw["fields"] = _use_field_types(raw.get("fields"), own_types)
            for v in raw.get("variations") or []:
                if isinstance(v, dict) and "fields" in v:
                    v["fields"] = _use_field_types(v["fields"], own_types)
        target = head.get("extends") if isinstance(head, dict) else None
        if target is not None:
            base = core.get(str(target))
            if base is None:
                report.warnings.append(f"{sub.name}: extends {target}, which isn't installed; left out.")
                continue
            _clean_variations(raw, f"{target}", report, scripts=scripts, known=core)
            taken = {v.id for v in base.variations}
            mine = []
            for v in raw["variations"]:
                if v["id"] in taken:
                    report.warnings.append(
                        f"{target}.{v['id']}: {target} already has a layout called {v['id']}; left out."
                    )
                    continue
                mine.append(v)
            if not mine:
                continue
            try:
                parsed = parse_component(
                    {"id": base.id, "version": base.version, "fields": base.fields, "html": base.html, "css": "",
                     "variations": mine},
                    "pack",
                )  # fmt: skip
            except ComponentError as exc:
                report.errors.append(str(exc))
                continue
            additions.setdefault(base.id, []).extend(replace(v, source=source) for v in parsed.variations)
            continue
        cid = str(raw.get("id", ""))
        if not COMPONENT_ID.match(cid) or cid.startswith(_RESERVED) or core.get(cid) is not None:
            report.errors.append(f"{sub.name}: a new type needs an id of its own, like acme/team (not core/…).")
            continue
        raw["html"], removed = clean_component_html(str(raw.get("html", "")), scripting=scripts)
        report.removed += [f"{cid}: {r}" for r in removed]
        css = str(raw.get("css", ""))
        if css.strip() and ((problem := check_css(css)) or (problems := brand_problems(css))):
            why = f"its CSS {problem}" if problem else f"it doesn't follow the brand ({'; '.join(problems[:6])})"
            report.errors.append(f"{cid}: {why}")
            continue
        _clean_variations(raw, cid, report, scripts=scripts, known=core)
        if not raw["variations"]:
            report.errors.append(f"{cid}: none of its layouts could be used.")
            continue
        try:
            component = parse_component(raw, "pack")
        except ComponentError as exc:
            report.errors.append(str(exc))
            continue
        types.append(replace(component, variations=tuple(replace(v, source=source) for v in component.variations)))
    if not types and not additions and not meta["hooks"] and not report.errors:
        report.errors.append("The pack has no section types, layouts or hooks.")
    if report.errors:
        return None
    installed = ""
    if (folder / ".installed.json").is_file():
        installed = str(json.loads((folder / ".installed.json").read_text()).get("installed", ""))
    return Pack(
        id=meta["id"], name=meta["name"], version=meta["version"], author=meta["author"], license=meta["license"],
        description=meta["description"], scripts=scripts, installed=installed, types=tuple(types),
        additions={k: tuple(v) for k, v in additions.items()}, field_types=tuple(meta["fieldTypes"]),
        hooks=tuple(meta["hooks"]),
    )  # fmt: skip


# --------------------------------------------------------------------------- installing


def _pending(settings: Settings) -> Path:
    return packs_dir(settings) / ".pending"


def review_upload(settings: Settings, data: bytes, core: Library) -> dict[str, Any]:
    """Unpack and check an uploaded pack, keep it waiting, and say what installing it would do."""
    report = Report()
    token = secrets.token_hex(12)
    folder = _pending(settings) / token
    folder.mkdir(parents=True)
    extract_zip(data, folder, report, PACK_EXTENSIONS)
    if report.errors:
        shutil.rmtree(folder, ignore_errors=True)
        raise PackProblem(report)
    # Read twice: what it brings with its scripts, and what's left without them.
    with_scripts = read_pack(folder, core, Report(), scripts=True)
    pack = read_pack(folder, core, report, scripts=True)
    if pack is None or with_scripts is None:
        shutil.rmtree(folder, ignore_errors=True)
        raise PackProblem(report)
    if pack.id == OWN_PACK:
        shutil.rmtree(folder, ignore_errors=True)
        report.errors.append("That id belongs to the sections made with the builder; give the pack its own id.")
        raise PackProblem(report)
    current = core.packs.get(pack.id)
    return {
        "token": token,
        "pack": pack.summary(),
        "scripts": scripts_in(folder),
        "report": report.as_dict(),
        "installed": current.summary() if current else None,
    }


def install_pending(settings: Settings, token: str, core: Library, *, approve_scripts: bool) -> Pack:
    if not re.fullmatch(r"[0-9a-f]{24}", token) or not (_pending(settings) / token).is_dir():
        raise FileNotFoundError(token)
    staging = _pending(settings) / token
    report = Report()
    pack = read_pack(staging, core, report, scripts=approve_scripts)
    if pack is None:
        raise PackProblem(report)
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    (staging / ".installed.json").write_text(json.dumps({"scripts": approve_scripts, "installed": stamp}))
    target = packs_dir(settings) / pack.id
    old = target.with_name(f".old-{pack.id}")
    if target.exists():
        shutil.rmtree(old, ignore_errors=True)
        target.rename(old)
    staging.rename(target)
    shutil.rmtree(old, ignore_errors=True)
    installed = replace(pack, installed=stamp)
    core.packs[pack.id] = installed
    return installed


def discard_pending(settings: Settings, token: str) -> None:
    if re.fullmatch(r"[0-9a-f]{24}", token):
        shutil.rmtree(_pending(settings) / token, ignore_errors=True)


def load_packs(settings: Settings, core: Library) -> dict[str, Pack]:
    """The installed packs (a broken one is skipped, so the app still starts)."""
    out: dict[str, Pack] = {}
    root = packs_dir(settings)
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        if folder.name.startswith(".") or folder.name == OWN_PACK or not (folder / "pack.json").is_file():
            continue
        try:
            approved = bool(json.loads((folder / ".installed.json").read_text()).get("scripts"))
        except (OSError, json.JSONDecodeError):
            approved = False
        pack = read_pack(folder, core, Report(), scripts=approved)
        if pack is not None:
            out[pack.id] = pack
    return out


def remove_pack(settings: Settings, core: Library, pack_id: str) -> None:
    if pack_id not in core.packs:
        raise FileNotFoundError(pack_id)
    shutil.rmtree(packs_dir(settings) / pack_id, ignore_errors=True)
    core.packs.pop(pack_id, None)


def uses(pack: Pack, sections: list[tuple[str, str | None]]) -> int:
    """How many of these (component, variant) sections use the pack's types or layouts."""
    types = {c.id for c in pack.types}
    added = {(t, v.id) for t, vs in pack.additions.items() for v in vs}
    return sum(1 for cid, variant in sections if cid in types or (cid, variant) in added)


# --------------------------------------------------------------------------- exporting


def export_pack(component: Component, variation_id: str | None, version: str = "1.0.0") -> tuple[str, bytes]:
    """A section type (or one of its layouts) as a pack zip: `(file name, bytes)`.

    A type of the app's own is exported as more layouts for it (`extends`), with each layout's id
    and name marked as a copy, so it can be changed and uploaded again beside the original."""
    own = component.source in ("core", "template") or component.id.startswith(_RESERVED)
    chosen = [v for v in component.variations if variation_id in (None, v.id)]
    if not chosen:
        raise KeyError(variation_id)
    slug = component.id.replace("/", "-") + (f"-{variation_id}" if variation_id else "")
    folder = component.id.split("/")[1]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("pack.json", json.dumps({
            "format": FORMAT, "id": f"export.{slug}", "name": f"{component.name}" + (f": {chosen[0].name}" if variation_id else ""),
            "version": version, "author": {"name": ""}, "license": "", "description": f"Exported from Pages ({component.id}).",
        }, indent=2, ensure_ascii=False))  # fmt: skip
        ids = []
        for v in chosen:
            vid = f"{v.id}-copy" if own else v.id
            ids.append(vid)
            base = f"{folder}/variations/{vid}/"
            meta: dict[str, Any] = {"name": f"{v.name} (copy)" if own else v.name}
            if v.fields:
                meta["fields"] = v.fields
            if v.shows is not None:
                meta["shows"] = v.shows
            if v.requires:
                meta["requires"] = list(v.requires)
            zf.writestr(base + "variation.json", json.dumps(meta, indent=2, ensure_ascii=False))
            if v.own_html or own:
                zf.writestr(base + "section.html", v.html)
            if v.css:
                zf.writestr(base + "section.css", v.css)
            if v.script:
                zf.writestr(base + "section.js", v.script)
        if own:
            zf.writestr(f"{folder}/type.json", json.dumps({"extends": component.id}, indent=2))
        else:
            zf.writestr(f"{folder}/type.json", json.dumps({
                "id": component.id, "version": component.version, "name": component.name, "category": component.category,
                "icon": component.icon, "placement": component.placement, "fields": component.fields, "variations": ids,
            }, indent=2, ensure_ascii=False))  # fmt: skip
            zf.writestr(f"{folder}/section.html", component.html)
            if component.base_css.strip():
                zf.writestr(f"{folder}/section.css", component.base_css)
    return f"{slug}.zip", buf.getvalue()
