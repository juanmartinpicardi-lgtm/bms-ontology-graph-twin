"""Every control a person can click or type into in the React app, read from the source (web/src/**/*.tsx).

The voice layer (web/src/dock/screen.ts) finds a control on screen by the words a person would call it by: its
`data-voice` hook, aria-label, visible text, title, placeholder or label. This module reads the same things from
the JSX, so a test can fail when someone adds a control the voice layer could not find:

    for c in scan():            # Control(file, line, tag, name, how, role)
        ...
    problems()                  # controls with no name a person could say, or clickable non-controls the DOM scan
                                # cannot see (a <div onClick> without role= or data-voice)

It is a reader of the source, not a JSX parser: good enough for the shapes this codebase uses, and the headless test
(tests/test_voice_controls.py, PM_HEADLESS=1) checks the same rule on the live pages.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web/src"

# tags that are controls by themselves; any other tag with an event handler must say role= or data-voice
CONTROL_TAGS = {"button", "a", "input", "select", "textarea", "NavLink", "Link", "summary", "label"}
# a click handler makes any element a control; a form's onSubmit, a drop zone's onDrop or a container's onKeyDown do not
# (the form's button, the button that opens the file picker and the keys are the controls)
HANDLERS = ("onClick", "onPointerDown", "onMouseDown", "onDoubleClick")
_OPEN = re.compile(r"<([A-Za-z][\w.]*)\b")


@dataclass
class Control:
    file: str        # relative to web/src
    line: int
    tag: str
    name: str        # what a person would call it, as far as the source says ("{expr}" when it is computed)
    how: str         # data-voice | aria-label | text | title | placeholder | label | value | via | upload | none
    role: str        # button | link | field | choice | toggle | tab | option | upload | row | other
    attrs: str = ""  # the opening tag, for the report


def _tag_end(src: str, i: int) -> int:
    """Index just past the '>' closing the opening tag that starts at src[i] == '<' (skips {...} and strings)."""
    depth, q, k = 0, "", i + 1
    while k < len(src):
        c = src[k]
        if q:
            if c == "\\":
                k += 2
                continue
            if c == q:
                q = ""
        elif c in "\"'`":
            q = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif c == ">" and depth == 0:
            return k + 1
        k += 1
    return len(src)


def _attr(tag: str, name: str) -> str | None:
    m = re.search(rf"\b{name}=(\"[^\"]*\"|'[^']*'|\{{)", tag)
    if not m:
        return None
    v = m.group(1)
    if v != "{":
        return v[1:-1]
    # a {expression}: take it balanced
    start, depth = m.end() - 1, 0
    for k in range(start, len(tag)):
        if tag[k] == "{":
            depth += 1
        elif tag[k] == "}":
            depth -= 1
            if depth == 0:
                return "{" + tag[start + 1:k].strip() + "}"
    return "{…}"


def _inner_text(src: str, start: int, tag: str) -> str:
    """The text between the opening tag and its closing tag: literals kept, {expressions} kept as {…}, tags dropped."""
    end = src.find(f"</{tag}>", start)
    if end < 0 or end - start > 2500:
        return ""
    body = src[start:end]
    body = re.sub(r"<[A-Z][\w.]*\b[^>]*/>", " ", body)            # icons and other components
    body = re.sub(r"</?[a-z][^>]*>", " ", body)                      # inner html tags
    body = re.sub(r"\{\s*/\*.*?\*/\s*\}", " ", body, flags=re.S)     # comments
    words = re.sub(r"\s+", " ", body).strip()
    return words


def _role(tag: str, attrs: str) -> str:
    r = _attr(attrs, "role")
    if r and not r.startswith("{"):
        return {"tab": "tab", "option": "option", "treeitem": "option", "switch": "toggle", "checkbox": "toggle",
                "menuitem": "button", "link": "link"}.get(r, "button" if r == "button" else "other")
    if tag == "input":
        t = (_attr(attrs, "type") or "text")
        return "upload" if t == "file" else "toggle" if t in ("checkbox", "radio") else "button" if t in (
            "button", "submit") else "field"
    if tag in ("select",):
        return "choice"
    if tag == "textarea":
        return "field"
    if tag in ("a", "NavLink", "Link"):
        return "link"
    if "aria-pressed" in attrs:
        return "toggle"
    if tag == "button":
        return "button"
    if tag == "tr":
        return "row"
    return "other"


def scan(root: Path = WEB) -> list[Control]:
    out: list[Control] = []
    for f in sorted(root.rglob("*.tsx")):
        src = f.read_text()
        rel = str(f.relative_to(root))
        for m in _OPEN.finditer(src):
            tag = m.group(1)
            end = _tag_end(src, m.start())
            attrs = src[m.start():end]
            handled = any(re.search(rf"\b{h}=", attrs) for h in HANDLERS)
            if tag not in CONTROL_TAGS and not handled:
                continue
            if tag == "label" and not handled:
                continue  # a label wraps its field; the field is the control
            if tag == "a" and not re.search(r"\bhref=", attrs) and not handled:
                continue
            if tag[0].isupper() and tag not in ("NavLink", "Link"):
                continue  # a component: its own file has the control (Popover triggers are render props)
            if tag == "input" and (_attr(attrs, "type") or "") == "hidden":
                continue
            if tag == "form":
                continue
            line = src.count("\n", 0, m.start()) + 1
            name, how = "", "none"
            if (via := _attr(attrs, "data-voice-via")) is not None:
                # reached by a tool, not by a press (or not a control at all): the attribute says how
                out.append(Control(rel, line, tag, via, "via", _role(tag, attrs), re.sub(r"\s+", " ", attrs)[:200]))
                continue
            if tag == "input" and (_attr(attrs, "type") or "") == "file":
                # the hidden file input a button opens: the browser's file picker needs the person's hands
                out.append(Control(rel, line, tag, "file picker", "upload", "upload", re.sub(r"\s+", " ", attrs)[:200]))
                continue
            for key, label in (("data-voice", "data-voice"), ("aria-label", "aria-label")):
                if (v := _attr(attrs, key)) is not None:
                    name, how = v, label
                    break
            if not name and not attrs.endswith("/>") and tag != "select":  # a drop-down's options are not its name
                text = _inner_text(src, end, tag)
                if text:
                    name, how = text, "text"
            if not name:
                for key in ("title", "placeholder", "value", "name"):
                    # a field's value is what is in it, not its name (only a button input says its name in value)
                    if key == "value" and not (tag == "input" and _attr(attrs, "type") in ("button", "submit", "reset")):
                        continue
                    if (v := _attr(attrs, key)) is not None and v:
                        name, how = v, key if key != "name" else "label"
                        break
            if not name and tag in ("input", "select", "textarea"):
                # wrapped by a <label>: the label's words (before or after the field) name it
                before = src[max(0, m.start() - 400):m.start()]
                opens = [x for x in re.finditer(r"<label\b", before)]
                if opens and "</label>" not in before[opens[-1].start():]:
                    lstart = max(0, m.start() - 400) + opens[-1].start()
                    lend = src.find("</label>", end)
                    body = src[_tag_end(src, lstart):lend] if lend > 0 else ""
                    body = body.replace(attrs, " ")
                    text = re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", body)).strip()
                    if text:
                        name, how = text, "label"
            out.append(Control(rel, line, tag, name[:120], how, _role(tag, attrs), re.sub(r"\s+", " ", attrs)[:200]))
    return out


def problems(controls: list[Control] | None = None) -> list[str]:
    """What the voice layer could not reach: a control with no name, or a clickable element that is not a control
    (div, span, tr, li, svg...) without role= or data-voice, which the DOM scan does not list."""
    out = []
    for c in controls if controls is not None else scan():
        if c.how == "none":
            out.append(f"{c.file}:{c.line} <{c.tag}> has no name a person could say (add text, title, aria-label "
                       f"or data-voice)")
        if c.tag == "tr" and "data-voice-row" not in c.attrs and "data-voice" not in c.attrs and c.how != "via":
            out.append(f"{c.file}:{c.line} <tr> is clickable but the voice layer cannot list it (add data-voice-row: "
                       f"its first cell names it)")
        if c.tag not in CONTROL_TAGS and c.role == "other" and "data-voice" not in c.attrs and c.how != "via":
            out.append(f"{c.file}:{c.line} <{c.tag}> is clickable but not a control (add role=\"button\" and a "
                       f"name, or data-voice)")
    return out
