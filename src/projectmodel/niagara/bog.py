"""Niagara `.bog` files: read and write them without Workbench.

A `.bog` is a zip holding one `file.xml` (a station template's `.ntpl` holds `template.bog`, itself such a zip). The XML
is a `bajaObjectGraph`: nested `<p>` elements (properties and components) and `<a>` (actions), with these attributes:

    n  slot name, escaped (SlotPath: letters, digits after the first, `_`; anything else `$xx`, e.g. `hs$3aequip`)
    h  handle, hex, unique in the station (relations and history sources point at it: `h:1a2`)
    t  type, `prefix:Type`; a prefix is declared once with `m="prefix=module"` on the first element that uses it
    f  flags (r readonly, h hidden, m metadata...),  x  slot facets,  v  the value, encoded as text

Formats checked against real stations saved by Workbench (data/raw/niagara/, SOURCES.md). Here a component is a `Comp`
with its module-qualified type (`control:NumericPoint`), so the prefixes a file happens to use do not matter: reading a
file and writing it back gives the same tree (`same_tree`), and the writer declares each module once, as Niagara does.

    root, meta = read(path_or_bytes)       # Comp tree + the bajaObjectGraph attributes
    data = write(root, meta)               # .bog bytes (a zip with file.xml)
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

PREFIXES = {"baja": "b", "control": "c", "driver": "d", "alarm": "a", "history": "h", "bacnet": "bac",
            "tagdictionary": "td", "niagaraDriver": "nd", "web": "w", "fox": "f", "kitControl": "kitControl",
            "haystack": "haystack", "program": "p", "search": "s", "box": "box", "platform": "plat"}
ATTRS = ("n", "h", "m", "f", "x", "t", "v")  # the order Workbench writes them in (m is placed by the writer)


class BogError(ValueError):
    pass


@dataclass
class Comp:
    name: str | None                     # unescaped slot name; None for the root
    type: str | None = None              # "module:Type", None for a frozen property written without its type
    value: str | None = None
    handle: str | None = None
    flags: str | None = None
    facets: str | None = None
    tag: str = "p"                       # "p" property or component, "a" action, "t" topic
    children: list["Comp"] = field(default_factory=list)
    extra: dict[str, str] = field(default_factory=dict)  # any other attribute, kept as is

    def add(self, c: "Comp") -> "Comp":
        self.children.append(c)
        return c

    def child(self, name: str) -> "Comp | None":
        return next((c for c in self.children if c.name == name), None)

    def walk(self, path: str = ""):
        """(slot path, comp) for this component and every one under it; the root's path is "/"."""
        here = path if self.name is None else f"{path}/{escape(self.name)}"
        yield (here or "/"), self
        for c in self.children:
            yield from c.walk("" if self.name is None else here)

    @property
    def module(self) -> str | None:
        return self.type.split(":", 1)[0] if self.type else None


# slot names ---------------------------------------------------------------------------------------------------------

def escape(name: str) -> str:
    """Niagara SlotPath escaping: `$` plus two lowercase hex digits for any character other than a letter, a digit
    after the first character, or `_`; `$uxxxx` above 0xff."""
    out = []
    for i, ch in enumerate(name):
        if ch.isascii() and (ch.isalpha() or ch == "_" or (ch.isdigit() and i > 0)):
            out.append(ch)
        elif ord(ch) <= 0xFF:
            out.append(f"${ord(ch):02x}")
        else:
            out.append(f"$u{ord(ch):04x}")
    return "".join(out)


def unescape(name: str) -> str:
    return re.sub(r"\$u([0-9a-fA-F]{4})|\$([0-9a-fA-F]{2})",
                  lambda m: chr(int(m.group(1) or m.group(2), 16)), name)


def safe_name(text: str) -> str:
    """A readable slot name from a label: what Workbench makes of a typed name (spaces and dashes become `_`)."""
    s = re.sub(r"[^A-Za-z0-9_]+", "_", text.strip()).strip("_") or "x"
    return f"_{s}" if s[0].isdigit() else s


# read ---------------------------------------------------------------------------------------------------------------

def xml_of(data: bytes | str | Path) -> bytes:
    """The bajaObjectGraph XML inside a .bog, an .ntpl (station template) or a plain .xml export."""
    if isinstance(data, (str, Path)):
        data = Path(data).read_bytes()
    if data[:2] != b"PK":
        return data
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise BogError(f"the file does not unzip: {e}") from e
    with z:
        names = z.namelist()
        if "file.xml" in names:
            return z.read("file.xml")
        if "template.bog" in names:
            return xml_of(z.read("template.bog"))
        xs = [n for n in names if n.endswith(".xml")]
        if not xs:
            raise BogError(f"no file.xml in the archive ({', '.join(names)})")
        return z.read(xs[0])


def read(data: bytes | str | Path) -> tuple[Comp, dict]:
    """The component tree and the bajaObjectGraph attributes. Raises BogError on a file that is not a station graph."""
    raw = xml_of(data)
    try:
        doc = ET.fromstring(raw)
    except ET.ParseError as e:
        raise BogError(f"the XML does not parse: {e}") from e
    if doc.tag != "bajaObjectGraph":
        raise BogError(f"root element is <{doc.tag}>, not <bajaObjectGraph>")
    elems = [e for e in doc if e.tag in ("p", "a", "t")]
    if len(elems) != 1:
        raise BogError(f"expected one root component, found {len(elems)}")
    prefixes: dict[str, str] = {}
    return _comp(elems[0], prefixes, root=True), dict(doc.attrib)


def _comp(e: ET.Element, prefixes: dict[str, str], root: bool = False) -> Comp:
    a = dict(e.attrib)
    if "m" in a:
        for decl in a.pop("m").split():
            p, _, mod = decl.partition("=")
            prefixes[p] = mod
    t = a.pop("t", None)
    if t is not None:
        p, _, typ = t.partition(":")
        if p not in prefixes:
            raise BogError(f"type {t} uses prefix {p!r} before any m=\"{p}=module\" declares it")
        t = f"{prefixes[p]}:{typ}"
    name = a.pop("n", None)
    c = Comp(None if root and name is None else unescape(name) if name is not None else None, t, a.pop("v", None),
             a.pop("h", None), a.pop("f", None), a.pop("x", None), e.tag, extra=a)
    c.children = [_comp(k, prefixes) for k in e if k.tag in ("p", "a", "t")]
    return c


# write --------------------------------------------------------------------------------------------------------------

def to_xml(root: Comp, meta: dict | None = None, comments: bool = True) -> bytes:
    """The bajaObjectGraph XML, laid out as Workbench writes it: one element per line, one space of indent per level,
    a `<!-- /slot/path -->` comment before each component that has a handle."""
    meta = dict(meta or {"version": "4.0"})
    declared: dict[str, str] = {}
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             "<bajaObjectGraph" + "".join(f' {k}="{_q(v)}"' for k, v in meta.items()) + ">"]

    def prefix(module: str) -> tuple[str, str | None]:
        if module in declared:
            return declared[module], None
        p = PREFIXES.get(module, module)
        while p in declared.values():
            p += "x"
        declared[module] = p
        return p, f"{p}={module}"

    def emit(c: Comp, depth: int, path: str) -> None:
        here = path if c.name is None else f"{path}/{escape(c.name)}"
        if comments and c.handle and c.name is not None and depth > 0:
            lines.append(" " * depth + f"<!-- {here} -->")
        attrs: list[tuple[str, str]] = []
        m = t = None
        if c.type:
            mod, _, typ = c.type.partition(":")
            p, m = prefix(mod)
            t = f"{p}:{typ}"
        for k in ATTRS:
            v = {"n": escape(c.name) if c.name is not None else None, "h": c.handle, "m": m, "f": c.flags,
                 "x": c.facets, "t": t, "v": c.value}[k]
            if v is not None:
                attrs.append((k, v))
        attrs += list(c.extra.items())
        head = " " * depth + f"<{c.tag}" + "".join(f' {k}="{_q(v)}"' for k, v in attrs)
        if not c.children:
            lines.append(head + "/>")
            return
        lines.append(head + ">")
        for k in c.children:
            emit(k, depth + 1, "" if c.name is None else here)
        lines.append(" " * depth + f"</{c.tag}>")

    emit(root, 0, "")
    lines.append("</bajaObjectGraph>")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _q(v: str) -> str:
    out = []
    for ch in v:
        if ch == "&":
            out.append("&amp;")
        elif ch == "<":
            out.append("&lt;")
        elif ch == ">":
            out.append("&gt;")
        elif ch == '"':
            out.append("&#x22;")
        elif ch in "\n\r\t" or ord(ch) > 0x7E:
            out.append(f"&#x{ord(ch):x};")
        else:
            out.append(ch)
    return "".join(out)


def write(root: Comp, meta: dict | None = None) -> bytes:
    """A .bog: a zip holding file.xml (fixed timestamps, so the same station gives the same bytes)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        info = zipfile.ZipInfo("file.xml", date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, to_xml(root, meta))
    return buf.getvalue()


def same_tree(a: Comp, b: Comp) -> list[str]:
    """Where two trees differ (empty: the same). Compares names, types, values, handles, flags, facets and order."""
    out: list[str] = []

    def cmp(x: Comp, y: Comp, path: str) -> None:
        for f in ("name", "type", "value", "handle", "flags", "facets", "tag", "extra"):
            if getattr(x, f) != getattr(y, f):
                out.append(f"{path or '/'}: {f} {getattr(x, f)!r} != {getattr(y, f)!r}")
        if [k.name for k in x.children] != [k.name for k in y.children]:
            out.append(f"{path or '/'}: children differ")
            return
        for k1, k2 in zip(x.children, y.children):
            cmp(k1, k2, f"{path}/{escape(k1.name) if k1.name is not None else '?'}")

    cmp(a, b, "")
    return out


class Handles:
    """Hex handles for a new station, unique and increasing, as Niagara gives them."""

    def __init__(self, start: int = 1):
        self.n = start

    def __call__(self) -> str:
        h = f"{self.n:x}"
        self.n += 1
        return h
