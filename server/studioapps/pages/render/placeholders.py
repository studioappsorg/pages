"""The placeholder language used in component HTML, and nothing more.

    {{field}}  {{hero.heading}}  {{globals.siteName}}  {{this}}  {{@index}}
    {{#if field}} … {{else}} … {{/if}}
    {{#unless field}} … {{/unless}}
    {{#each list}} … {{else}} … {{/each}}
    {{! a comment }}
    {{> buttons buttons}}  {{> logo}}  {{> icon 'check'}}   (elements, below)

Every value is HTML-escaped when it's written out, except `Markup` values, which the renderer
only makes from rich text and markdown it has already sanitised. There is no way for a template
to write raw HTML, call code, or reach anything outside the values it was given, so templates
from libraries and shares can't do anything a site owner didn't put in their own fields.

Inside `{{#each}}`, names are looked up on the current item first and then outwards, and
`{{@index}}` (from 0), `{{@number}}` (from 1), `{{@first}}` and `{{@last}}` describe the
position.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any


class Markup(str):
    """HTML that is safe to write out as it is (already sanitised by the renderer)."""

    __slots__ = ()


class TemplateError(ValueError):
    """A component's HTML uses the placeholder language wrongly."""

    def __init__(self, message: str, source: str, offset: int) -> None:
        line = source.count("\n", 0, offset) + 1
        super().__init__(f"{message} (line {line})")
        self.line = line


_TAG = re.compile(r"\{\{(.*?)\}\}", re.DOTALL)
_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
_PATH = re.compile(rf"^(?:@(?:index|number|first|last)|this|{_NAME}(?:\.{_NAME})*)$")
_BLOCKS = ("if", "unless", "each")

# Elements: small parts that are the same in every section, rendered by the app so they always
# follow the brand. `{{> name}}` renders one with the current values; `{{> name field}}` gives it a
# value (as `this`); `{{> icon 'check'}}` gives it a fixed word. The set is fixed: an element is
# either placeholder HTML (rendered like a section's) or a function the app provides.
ELEMENTS = ("buttons", "logo", "menu", "mode", "icon", "pager")
_ELEMENT = re.compile(r"^>\s*([a-z]+)(?:\s+(?:'([a-z0-9-]{1,40})'|([^\s']+)))?$")
_registry: dict[str, str | Callable[[Any], str]] = {}


def register_element(name: str, element: str | Callable[[Any], str]) -> None:
    """Give an element its HTML (placeholder source) or its function (value → safe HTML)."""
    if name not in ELEMENTS:
        raise ValueError(f"Unknown element {name}")
    _registry[name] = element


# --------------------------------------------------------------------------- tree


@dataclass(slots=True)
class _Text:
    text: str


@dataclass(slots=True)
class _Value:
    path: str


@dataclass(slots=True)
class _Block:
    kind: str
    path: str
    body: list[_Node] = field(default_factory=list)
    otherwise: list[_Node] = field(default_factory=list)


@dataclass(slots=True)
class _Element:
    name: str
    path: str | None
    literal: str | None


_Node = _Text | _Value | _Block | _Element


def _check_path(path: str, source: str, offset: int) -> str:
    if not _PATH.match(path):
        raise TemplateError(f"{{{{{path}}}}} isn't a field name", source, offset)
    return path


@lru_cache(maxsize=512)
def parse(source: str) -> tuple[_Node, ...]:
    """Parse once; the same component HTML is rendered many times."""
    root: list[_Node] = []
    stack: list[tuple[_Block, int, bool]] = []  # block, where it opened, in its {{else}} part

    def target() -> list[_Node]:
        if not stack:
            return root
        block, _, in_else = stack[-1]
        return block.otherwise if in_else else block.body

    def text(start: int, end: int) -> None:
        if end > start:
            chunk = source[start:end]
            if "{{" in chunk or "}}" in chunk:
                where = start + max(chunk.find("{{"), chunk.find("}}"))
                raise TemplateError("Unmatched {{ or }}", source, where)
            target().append(_Text(chunk))

    pos = 0
    for match in _TAG.finditer(source):
        text(pos, match.start())
        pos = match.end()
        raw = match.group(1)
        tag = raw.strip()
        at = match.start()
        if raw.startswith("{") or tag.startswith("{"):
            raise TemplateError("Raw HTML ({{{…}}}) isn't allowed; use a rich text field", source, at)
        if tag.startswith("!"):
            continue
        if tag.startswith(">"):
            m = _ELEMENT.match(tag)
            if not m or m.group(1) not in ELEMENTS:
                raise TemplateError(f"{{{{{tag}}}}} isn't an element ({', '.join(ELEMENTS)})", source, at)
            path = _check_path(m.group(3), source, at) if m.group(3) else None
            target().append(_Element(m.group(1), path, m.group(2)))
            continue
        if tag.startswith("#"):
            kind, _, rest = tag[1:].partition(" ")
            if kind not in _BLOCKS:
                raise TemplateError(f"Unknown block {{{{#{kind}}}}}", source, at)
            block = _Block(kind, _check_path(rest.strip(), source, at))
            target().append(block)
            stack.append((block, at, False))
        elif tag == "else":
            if not stack or stack[-1][2]:
                raise TemplateError("{{else}} without an open {{#if}} or {{#each}}", source, at)
            block, opened, _ = stack.pop()
            stack.append((block, opened, True))
        elif tag.startswith("/"):
            kind = tag[1:].strip()
            if not stack or stack[-1][0].kind != kind:
                raise TemplateError(f"{{{{/{kind}}}}} doesn't close the open block", source, at)
            stack.pop()
        else:
            target().append(_Value(_check_path(tag, source, at)))
    text(pos, len(source))
    if stack:
        block, opened, _ = stack[-1]
        raise TemplateError(f"{{{{#{block.kind} {block.path}}}}} is never closed", source, opened)
    return tuple(root)


def source(nodes: Sequence[_Node]) -> str:
    """Parsed nodes written back as placeholder source (the inverse of `parse`)."""
    out: list[str] = []
    for node in nodes:
        if isinstance(node, _Text):
            out.append(node.text)
        elif isinstance(node, _Value):
            out.append("{{" + node.path + "}}")
        elif isinstance(node, _Element):
            arg = f" '{node.literal}'" if node.literal is not None else f" {node.path}" if node.path else ""
            out.append("{{> " + node.name + arg + "}}")
        else:
            out.append("{{#" + node.kind + " " + node.path + "}}" + source(node.body))
            if node.otherwise:
                out.append("{{else}}" + source(node.otherwise))
            out.append("{{/" + node.kind + "}}")
    return "".join(out)


def each_body(template: str, path: str) -> str | None:
    """The source repeated by the first `{{#each path}}` in a template (None if there isn't one)."""

    def find(nodes: Sequence[_Node]) -> str | None:
        for node in nodes:
            if isinstance(node, _Block):
                if node.kind == "each" and node.path == path:
                    return source(node.body)
                found = find(node.body) or find(node.otherwise)
                if found is not None:
                    return found
        return None

    return find(parse(template))


def validate(source: str) -> None:
    """Raise TemplateError if the HTML's placeholders are wrong."""
    parse(source)


# --------------------------------------------------------------------------- rendering


@dataclass(slots=True)
class _Frame:
    value: Any
    index: int | None = None
    count: int = 0


def _lookup(path: str, frames: list[_Frame]) -> Any:
    top = frames[-1]
    if path.startswith("@"):
        if top.index is None:
            return None
        return {
            "@index": top.index,
            "@number": top.index + 1,
            "@first": top.index == 0,
            "@last": top.index == top.count - 1,
        }[path]
    if path == "this":
        return top.value
    first, *rest = path.split(".")
    for frame in reversed(frames):
        if isinstance(frame.value, Mapping) and first in frame.value:
            value: Any = frame.value[first]
            break
    else:
        return None
    for part in rest:
        if not isinstance(value, Mapping):
            return None
        value = value.get(part)
    return value


def truthy(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip() != ""
    if isinstance(value, Mapping | Sequence):
        return len(value) > 0
    return bool(value)


def _text(value: Any) -> str:
    if value is None or isinstance(value, Mapping | list | tuple):
        return ""
    if isinstance(value, Markup):
        return str(value)
    if isinstance(value, bool):
        return "true" if value else ""
    return html.escape(str(value), quote=True)


def _render(nodes: Sequence[_Node], frames: list[_Frame], out: list[str]) -> None:
    for node in nodes:
        if isinstance(node, _Text):
            out.append(node.text)
        elif isinstance(node, _Value):
            out.append(_text(_lookup(node.path, frames)))
        elif isinstance(node, _Element):
            _element(node, frames, out)
        elif node.kind == "each":
            items = _lookup(node.path, frames)
            if isinstance(items, list | tuple) and items:
                for i, item in enumerate(items):
                    frames.append(_Frame(item, i, len(items)))
                    _render(node.body, frames, out)
                    frames.pop()
            else:
                _render(node.otherwise, frames, out)
        else:
            yes = truthy(_lookup(node.path, frames))
            if node.kind == "unless":
                yes = not yes
            _render(node.body if yes else node.otherwise, frames, out)


def _element(node: _Element, frames: list[_Frame], out: list[str]) -> None:
    element = _registry.get(node.name)
    if element is None or len(frames) > 40:  # not provided, or elements inside elements gone too deep
        return
    value = node.literal if node.literal is not None else _lookup(node.path, frames) if node.path else None
    if callable(element):
        out.append(element(value))
        return
    if node.path is not None or node.literal is not None:
        frames.append(_Frame(value))
        _render(parse(element), frames, out)
        frames.pop()
    else:
        _render(parse(element), frames, out)


def render(source: str, values: Mapping[str, Any]) -> str:
    out: list[str] = []
    _render(parse(source), [_Frame(values)], out)
    return "".join(out)
