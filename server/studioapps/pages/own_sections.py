"""Your sections: what the section builder saves, kept as a pack the app writes itself.

It lives with the other packs (`packs/local.your-sections/`), so it is on for every site, can be
turned off per site, shows in the Library and exports like any pack. It holds:

    <slug>/type.json …              new section types (ids own/<slug>), each with its layouts
    <type>-more/type.json           {"extends": "core/hero"}: your layouts for an existing type

Every save is checked as an upload would be (cleaned HTML, safe CSS, the brand rule), and builder
layouts never run scripts. After a save the pack is read again and replaces the installed one.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import Settings
from .packs import FORMAT, OWN_PACK, Pack, PackProblem, brand_problems, packs_dir, read_pack
from .render.components import Component, Library
from .render.fields import FieldError, check_fields
from .render.safety import check_css, clean_component_html
from .templates import Report

PACK_ID = OWN_PACK
PREFIX = "own/"
_SLUG = re.compile(r"[^a-z0-9]+")


class SaveProblem(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def folder(settings: Settings) -> Path:
    return packs_dir(settings) / PACK_ID


def slug(text: str, fallback: str = "layout") -> str:
    out = _SLUG.sub("-", text.lower()).strip("-")[:40].strip("-")
    return out if out and out[0].isalpha() else f"{fallback}-{out}".strip("-")


@contextmanager
def _guarded(settings: Settings, core: Library) -> Iterator[Path]:
    """Change the pack's files, then read it again; if it can't be read, put the files back."""
    root = _ensure(settings)
    backup = root.with_name(".backup-" + PACK_ID)
    shutil.rmtree(backup, ignore_errors=True)
    shutil.copytree(root, backup)
    try:
        yield root
        reload(settings, core, strict=True)
    except BaseException:
        shutil.rmtree(root, ignore_errors=True)
        backup.rename(root)
        raise
    else:
        shutil.rmtree(backup, ignore_errors=True)


def _ensure(settings: Settings) -> Path:
    root = folder(settings)
    if not (root / "pack.json").is_file():
        root.mkdir(parents=True, exist_ok=True)
        (root / "pack.json").write_text(json.dumps({
            "format": FORMAT, "id": PACK_ID, "name": "Your sections", "version": "1.0.0",
            "author": {"name": ""}, "license": "",
            "description": "Section types and layouts made with the section builder.",
        }, indent=2))  # fmt: skip
        (root / ".installed.json").write_text(json.dumps({"scripts": False, "installed": ""}))
    return root


def _type_folder(root: Path, type_id: str) -> Path:
    if type_id.startswith(PREFIX):
        return root / type_id[len(PREFIX) :]
    return root / (type_id.replace("/", "-") + "-more")


def is_own_type(type_id: str) -> bool:
    return type_id.startswith(PREFIX)


def own_layouts(pack: Pack | None) -> set[tuple[str, str]]:
    """(type, layout) pairs this pack provides: the ones the builder may change or remove."""
    if pack is None:
        return set()
    out = {(c.id, v.id) for c in pack.types for v in c.variations}
    out |= {(t, v.id) for t, vs in pack.additions.items() for v in vs}
    return out


@dataclass(frozen=True, slots=True)
class Layout:
    """What the builder saves: a layout's template, its styles, its name and extra fields."""

    name: str
    html: str
    css: str
    fields: Sequence[Mapping[str, Any]] = ()


def check_layout(layout: Layout) -> list[str]:
    problems = []
    if problem := check_css(layout.css):
        problems.append(f"Its styles {problem.replace('the template', 'the layout')}.")
    elif found := brand_problems(layout.css):
        problems.append("Its styles don't follow the brand: " + "; ".join(found[:6]) + ".")
    if layout.fields:
        try:
            check_fields(list(layout.fields), "fields")
        except FieldError as exc:
            problems.append(f"Its fields: {exc}.")
    return problems


def _write_variation(path: Path, layout: Layout, html: str) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    meta: dict[str, Any] = {"name": layout.name[:60] or "Layout", "builder": True}
    if layout.fields:
        meta["fields"] = list(layout.fields)
    (path / "variation.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (path / "section.html").write_text(html, encoding="utf-8")
    if layout.css.strip():
        (path / "section.css").write_text(layout.css.strip() + "\n", encoding="utf-8")


def new_layout_id(component: Component | None, name: str, taken: set[str]) -> str:
    base = slug(name)
    if component is not None:
        taken = taken | {v.id for v in component.variations}
    vid, n = base, 2
    while vid in taken:
        vid, n = f"{base}-{n}", n + 1
    return vid


def save_layout(
    settings: Settings,
    core: Library,
    full: Library,
    *,
    type_id: str,
    layout: Layout,
    layout_id: str | None,
    new_type: Mapping[str, Any] | None = None,
) -> tuple[str, str]:
    """Save a layout (a new one when `layout_id` is None) and read the pack again. Returns `(type,
    layout)`. `full` is the library with every pack, where existing types are found."""
    problems = check_layout(layout)
    html, removed = clean_component_html(layout.html, scripting=False)
    if removed:
        problems += [f"Left out: {r}." for r in removed]
    if problems:
        raise SaveProblem(problems)
    mine = core.packs.get(PACK_ID)
    if new_type is not None:
        name = str(new_type.get("name") or "").strip()[:60]
        if not name:
            raise SaveProblem(["Give the section type a name."])
        fields = list(new_type.get("fields") or [])
        try:
            check_fields(fields, "fields")
        except FieldError as exc:
            raise SaveProblem([f"Its fields: {exc}."]) from exc
        base_id, n = PREFIX + slug(name, "section"), 2
        type_id = base_id
        while full.get(type_id) is not None or _type_folder(_ensure(settings), type_id).exists():
            type_id, n = f"{base_id}-{n}", n + 1
        vid = new_layout_id(None, layout.name or "standard", set())
        with _guarded(settings, core) as root:
            _new_type(root, type_id, name, new_type, fields, vid, layout, html)
        return type_id, vid

    component = full.get(type_id)
    if component is None:
        raise SaveProblem([f"{type_id} isn't installed."])
    with _guarded(settings, core) as root:
        vid = _save_in(root, mine, component, type_id, layout, layout_id, html)
    return type_id, vid


def _new_type(
    root: Path,
    type_id: str,
    name: str,
    new_type: Mapping[str, Any],
    fields: list[Any],
    vid: str,
    layout: Layout,
    html: str,
) -> None:
    tf = _type_folder(root, type_id)
    tf.mkdir(parents=True)
    (tf / "type.json").write_text(json.dumps({
            "id": type_id, "version": "1.0.0", "name": name,
            "category": str(new_type.get("category") or "Your sections")[:40],
            "icon": str(new_type.get("icon") or "square")[:40], "fields": fields, "variations": [vid],
        }, indent=2, ensure_ascii=False), encoding="utf-8")  # fmt: skip
    (tf / "section.html").write_text(html, encoding="utf-8")
    _write_variation(tf / "variations" / vid, layout, html)


def _save_in(
    root: Path, mine: Pack | None, component: Component, type_id: str, layout: Layout, layout_id: str | None, html: str
) -> str:
    tf = _type_folder(root, type_id)
    if layout_id is not None:
        if (type_id, layout_id) not in own_layouts(mine):
            raise SaveProblem(["Only layouts made with the builder can be changed here; save it as a new one."])
        vid = layout_id
    else:
        vid = new_layout_id(component, layout.name, _existing(tf))
    if is_own_type(type_id):
        meta = json.loads((tf / "type.json").read_text(encoding="utf-8"))
        if vid not in meta["variations"]:
            meta["variations"].append(vid)
            (tf / "type.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    elif not (tf / "type.json").is_file():
        tf.mkdir(parents=True, exist_ok=True)
        (tf / "type.json").write_text(json.dumps({"extends": type_id}, indent=2), encoding="utf-8")
    _write_variation(tf / "variations" / vid, layout, html)
    return vid


def set_type_fields(settings: Settings, core: Library, type_id: str, fields: Sequence[Mapping[str, Any]]) -> None:
    """Change the fields of one of your own section types."""
    if not is_own_type(type_id):
        raise SaveProblem(["Only your own section types' fields can be changed."])
    try:
        check_fields(list(fields), "fields")
    except FieldError as exc:
        raise SaveProblem([f"Its fields: {exc}."]) from exc
    with _guarded(settings, core) as root:
        tf = _type_folder(root, type_id)
        meta = json.loads((tf / "type.json").read_text(encoding="utf-8"))
        meta["fields"] = list(fields)
        (tf / "type.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def _existing(tf: Path) -> set[str]:
    return {p.name for p in (tf / "variations").iterdir() if p.is_dir()} if (tf / "variations").is_dir() else set()


def remove_layout(settings: Settings, core: Library, type_id: str, layout_id: str) -> None:
    if (type_id, layout_id) not in own_layouts(core.packs.get(PACK_ID)):
        raise FileNotFoundError(layout_id)
    with _guarded(settings, core) as root:
        tf = _type_folder(root, type_id)
        shutil.rmtree(tf / "variations" / layout_id, ignore_errors=True)
        if is_own_type(type_id):
            meta = json.loads((tf / "type.json").read_text(encoding="utf-8"))
            meta["variations"] = [v for v in meta["variations"] if v != layout_id]
            if meta["variations"]:
                (tf / "type.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
            else:
                shutil.rmtree(tf, ignore_errors=True)
        elif not _existing(tf):
            shutil.rmtree(tf, ignore_errors=True)


def known_for(core: Library) -> Library:
    """The library your layouts may extend: the app's own types and the other packs'."""
    return core.with_packs(p for pid, p in core.packs.items() if pid != PACK_ID)


def read(settings: Settings, core: Library) -> Pack | None:
    root = folder(settings)
    if not (root / "pack.json").is_file():
        return None
    report = Report()
    pack = read_pack(root, known_for(core), report, scripts=False)
    if pack is None and any("no section types" not in e for e in report.errors):
        raise PackProblem(report)
    return pack


def reload(settings: Settings, core: Library, *, strict: bool = False) -> None:
    """Read the pack again into the library (at start-up a broken one is skipped, not fatal)."""
    try:
        pack = read(settings, core)
    except PackProblem:
        if strict:
            raise
        pack = None
    core.packs.pop(PACK_ID, None)
    if pack is not None:
        core.packs[PACK_ID] = pack  # last, so it can add layouts to the other packs' types
