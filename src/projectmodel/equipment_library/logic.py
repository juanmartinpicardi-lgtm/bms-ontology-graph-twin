"""The Equipment library's Logic tab: the typical control logic of an entry, as a wiresheet bound to the entry's own
point list (React: web/src/library/LogicTab.tsx).

    load_sequences(km)          the typical sequences (knowledge_model/sequences/<family>.yaml), checked on load
    check_sequence(seq, km)     every problem in one sequence file
    sequence_for(template, km)  the sequence whose `templates` include a template id, or None
    logic_payload(entry, km)    the wiresheet for one library entry: inputs (its sensors) on the left, logic blocks in
                                the middle, outputs (its commands) on the right, each placed in a column and a row,
                                each bound to the entry's points or marked missing, each citing its source and method

Rules only: a sequence file is reviewed text with its sources, and binding uses the same slot rules as the entry's 3D
drawing. A point the logic needs that the entry's point list lacks is shown as missing, never invented. An entry's own
changes (`library/entries/<id>/logic.yaml`) are `llm` (a model read its controls manual: document and page cited) or
`human` (a person edited it: who and when). Nothing here calls a model and nothing is simulated: the values shown are
typical, adjustable values, and the payload says so.
"""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

from .catalog import LIBRARY_DIR, ROOT, Entry

SEQ_DIR = ROOT / "knowledge_model" / "sequences"
OWN = "logic.yaml"  # library/entries/<id>/logic.yaml: an entry's own blocks, values and drops

BLOCK_TYPES = {
    "pid": "PID loop", "reset": "Setpoint reset", "trim_respond": "Trim and respond", "select": "Select",
    "enable": "Enable", "interlock": "Interlock", "compare": "Compare", "limit": "Limit", "stage": "Staging",
    "lead_lag": "Lead / standby", "alarm": "Alarm", "requests": "Requests", "built_in": "Unit's own control",
}
KINDS = ("inputs", "params", "blocks", "outputs")
KIND_OF = {"inputs": "input", "params": "param", "blocks": "block", "outputs": "output"}
METHODS = ("rule", "llm", "human")
SPECIAL_REFS = ("library", "template")
# the keys a node, an option and a source may have. An unquoted comma inside a `{...}` line ends the value there and
# turns the rest into a key (`label: Power, current or energy` is the label "Power" and a key "current or energy"),
# so any other key is refused on load
NODE_KEYS = {"id", "label", "roles", "classes", "avoid", "prefer", "from", "what", "optional", "option", "unless",
             "value", "unit", "note", "source", "type", "in", "does",
             # an entry's own change (library/entries/<id>/logic.yaml)
             "method", "document", "page", "confidence", "by", "date", "why"}
OPTION_KEYS = {"label", "roles", "source", "without", "off_if"}
SOURCE_KEYS = {"ref", "section", "title"}


class LogicError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


# ---------------------------------------------------------------------- loading and checks


def _references() -> dict[str, dict]:
    path = LIBRARY_DIR / "references.yaml"
    return {r["id"]: r for r in (yaml.safe_load(path.read_text()) or {}).get("references", [])}


def check_sequence(seq: dict, km, refs: dict | None = None, name: str = "") -> list[str]:
    """Every problem in one sequence: ids, wires, roles, classes, sources, options and loops."""
    refs = _references() if refs is None else refs
    at = name or seq.get("id", "?")
    out: list[str] = []
    for key in ("id", "templates", "title", "about", "basis", "sources"):
        if not seq.get(key):
            out.append(f"{at}: no {key}")
    templates = [km.templates.get(t) for t in seq.get("templates", [])]
    for t, tid in zip(templates, seq.get("templates", [])):
        if t is None:
            out.append(f"{at}: unknown template {tid}")
    roles = {s.role for t in templates if t for s in t.slots}
    sources = seq.get("sources") or {}
    for key, s in sources.items():
        out += [f"{at}: source {key} has an unknown key {k!r} (quote a value with a comma)"
                for k in set(s or {}) - SOURCE_KEYS]
        ref = (s or {}).get("ref")
        if ref not in refs and ref not in SPECIAL_REFS:
            out.append(f"{at}: source {key} names an unknown reference {ref}")
        if ref == "ashrae-g36" and not s.get("section"):
            out.append(f"{at}: source {key} cites Guideline 36 without a section")
    if seq.get("basis") and seq["basis"] not in sources:
        out.append(f"{at}: basis {seq['basis']} is not a source")
    options = seq.get("options") or {}
    for oid, o in options.items():
        if False in o or True in o:
            out.append(f"{at}: option {oid} has a yes/no key (write `without`, not `off`)")
        out += [f"{at}: option {oid} has an unknown key {k!r} (quote a value with a comma)"
                for k in set(o) - OPTION_KEYS if isinstance(k, str)]
        if not o.get("label") or not o.get("roles"):
            out.append(f"{at}: option {oid} needs a label and roles")
        out += [f"{at}: option {oid} names an unknown role {r}" for r in o.get("roles", []) if r not in roles]
        if o.get("source") not in sources:
            out.append(f"{at}: option {oid} cites an unknown source {o.get('source')}")
    ids: dict[str, str] = {}
    for kind in KINDS:
        for n in seq.get(kind) or []:
            nid = n.get("id")
            if not nid or not n.get("label"):
                out.append(f"{at}: a node of {kind} has no id or label")
                continue
            if nid in ids:
                out.append(f"{at}: {nid} is used twice")
            ids[nid] = kind
    param_roles = {r for p in seq.get("params") or [] for r in p.get("roles", [])}
    for kind in KINDS:
        for n in seq.get(kind) or []:
            nid = n.get("id", "?")
            out += [f"{at}: {nid} has an unknown key {k!r} (quote a value with a comma)"
                    for k in set(n) - NODE_KEYS]
            out += [f"{at}: {nid} names an unknown role {r}" for r in n.get("roles", []) if r not in roles]
            out += [f"{at}: {nid} names an unknown class {c}" for c in n.get("classes", []) if c not in km.classes]
            for o in (n.get("option"), n.get("unless")):
                if o and o not in options:
                    out.append(f"{at}: {nid} depends on an unknown option {o}")
            if kind in ("inputs", "outputs") and n.get("from") != "system" and not (n.get("roles") or n.get("classes")):
                out.append(f"{at}: {nid} binds to nothing (give roles or classes, or from: system)")
            if n.get("from") == "system" and not n.get("what"):
                out.append(f"{at}: {nid} comes from the system but does not say from where")
            if kind in ("params", "blocks") and n.get("method", "rule") == "rule" and n.get("source") not in sources:
                out.append(f"{at}: {nid} cites an unknown source {n.get('source')}")
            if kind == "blocks":
                if n.get("type") not in BLOCK_TYPES:
                    out.append(f"{at}: {nid} has an unknown block type {n.get('type')}")
                if not n.get("does"):
                    out.append(f"{at}: {nid} does not say what it does")
            if kind in ("blocks", "outputs"):
                if not n.get("in"):
                    out.append(f"{at}: {nid} has no inputs")
                for src in n.get("in") or []:
                    if src not in ids:
                        out.append(f"{at}: {nid} is wired from an unknown node {src}")
                    elif ids[src] == "outputs":
                        out.append(f"{at}: {nid} is wired from an output ({src})")
            if kind == "outputs":
                out += [f"{at}: {nid} writes {r}, which a parameter also binds" for r in n.get("roles", [])
                        if r in param_roles]
    # no loop through the blocks: a wiresheet reads left to right
    deps = {n["id"]: [s for s in n.get("in", []) if ids.get(s) == "blocks"] for n in seq.get("blocks") or []
            if n.get("id")}
    state: dict[str, int] = {}

    def visit(b: str, path: list[str]) -> None:
        if state.get(b) == 2:
            return
        if state.get(b) == 1:
            out.append(f"{at}: the wires loop: {' -> '.join(path + [b])}")
            return
        state[b] = 1
        for d in deps.get(b, []):
            visit(d, path + [b])
        state[b] = 2

    for b in deps:
        visit(b, [])
    return out


_CACHE: dict[tuple, dict] = {}


def load_sequences(km, seq_dir: Path = SEQ_DIR) -> dict[str, dict]:
    """{sequence id: sequence}, every file checked. Raises LogicError with every problem found."""
    files = sorted(seq_dir.glob("*.yaml"))
    key = (str(seq_dir), tuple((f.name, f.stat().st_mtime_ns) for f in files), id(km))
    if key in _CACHE:
        return _CACHE[key]
    refs = _references()
    seqs, problems = {}, []
    for f in files:
        seq = yaml.safe_load(f.read_text()) or {}
        if seq.get("id") != f.stem:
            problems.append(f"{f.name}: id must be {f.stem}")
        problems += check_sequence(seq, km, refs, f.name)
        seqs[f.stem] = seq
    owners: dict[str, str] = {}
    for sid, seq in seqs.items():
        for t in seq.get("templates", []):
            if t in owners:
                problems.append(f"{sid}.yaml: template {t} already has the {owners[t]} sequence")
            owners[t] = sid
    if problems:
        raise LogicError(problems)
    _CACHE.clear()
    _CACHE[key] = seqs
    return seqs


def sequence_for(template: str | None, km, seq_dir: Path = SEQ_DIR) -> dict | None:
    if not template:
        return None
    return next((s for s in load_sequences(km, seq_dir).values() if template in s.get("templates", [])), None)


# ---------------------------------------------------------------------- an entry's own changes


def own_changes(e: Entry, root: Path = LIBRARY_DIR) -> dict:
    """The entry's own logic.yaml, checked: an llm block cites one of the entry's documents and a page; a human change
    says who made it."""
    path = root / "entries" / e.id / OWN
    if not path.exists():
        return {}
    own = yaml.safe_load(path.read_text()) or {}
    docs = {d.id for d in e.documents}
    problems = []
    for kind in ("blocks", "params", "drop"):
        for n in own.get(kind) or []:
            m = n.get("method")
            if m not in ("llm", "human"):
                problems.append(f"{e.id}/{OWN}: {n.get('id')} must be method llm or human, not {m}")
            if m == "llm" and (n.get("document") not in docs or not n.get("page")):
                problems.append(f"{e.id}/{OWN}: {n.get('id')} was read by a model: cite one of the entry's documents"
                                f" and a page")
            if m == "human" and not n.get("by"):
                problems.append(f"{e.id}/{OWN}: {n.get('id')} was changed by a person: say who")
    if problems:
        raise LogicError(problems)
    return own


def _apply(seq: dict, own: dict) -> tuple[dict, list[dict]]:
    """The sequence with the entry's own changes applied, and the blocks they drop (with who and why)."""
    seq = copy.deepcopy(seq)
    for b in own.get("blocks") or []:
        blocks = seq.setdefault("blocks", [])
        i = next((k for k, x in enumerate(blocks) if x["id"] == b["id"]), None)
        if i is None:
            blocks.append(dict(b))
        else:
            blocks[i] = {**blocks[i], **b}
    for p in own.get("params") or []:
        for x in seq.get("params") or []:
            if x["id"] == p["id"]:
                x.update({k: v for k, v in p.items() if k != "id"})
    dropped = []
    gone = set()
    for d in own.get("drop") or []:
        seq["blocks"] = [b for b in seq.get("blocks") or [] if b["id"] != d["id"]]
        gone.add(d["id"])
        dropped.append(d)
    # what read only from a dropped block goes too (an output with nothing left to write it); other wires lose it
    while gone:
        more = set()
        for kind in ("blocks", "outputs"):
            for n in seq.get(kind) or []:
                if set(n.get("in", [])) & gone:
                    n["in"] = [s for s in n["in"] if s not in gone]
                    if not n["in"]:
                        more.add(n["id"])
            seq[kind] = [n for n in seq.get(kind) or [] if n["id"] not in more]
        gone = more
    return seq, dropped


# ---------------------------------------------------------------------- binding to the entry's points


def bind(e: Entry, km) -> dict[str, list[int]]:
    """{template role: [indexes into e.points]}, by the same rule as the entry's 3D drawing: a stand-in's point is
    named by its role; a real point is placed on the slot its class (and name words) fills."""
    from ..equipment_view import assign_slots
    t = km.templates.get(e.template or "")
    if t is None:
        return {}
    roles = {s.role for s in t.slots}
    found: dict[str, list[int]] = {}
    free = []
    for i, p in enumerate(e.points):
        if p.protocol == "template" and p.name in roles:
            found.setdefault(p.name, []).append(i)
        else:
            free.append({"id": str(i), "label": p.name, "cls": p.cls, "context": p.description})
    slots, _ = assign_slots(t, free, km)
    for role, ids in slots.items():
        found.setdefault(role, []).extend(int(x) for x in ids)
    return found


def _matches(n: dict, e: Entry, roles: dict[str, list[int]], km) -> list[int]:
    """The entry's points that stand for a node: on one of its roles, or of one of its classes. `avoid` drops a point
    whose name has one of those words (a supply fan's status is not the exhaust fan's); `prefer` keeps only the points
    whose name has one of its words, when any has."""
    hits = [i for r in n.get("roles", []) for i in roles.get(r, [])]
    for c in n.get("classes", []):
        hits += [i for i, p in enumerate(e.points) if p.cls and (p.cls == c or km.is_a(p.cls, c))]
    hits = sorted(set(hits))
    name = lambda i: f"{e.points[i].name} {e.points[i].description}".lower()  # noqa: E731
    hits = [i for i in hits if not any(w in name(i) for w in n.get("avoid", []))]
    liked = [i for i in hits if any(w in name(i) for w in n.get("prefer", []))]
    return liked or hits


# ---------------------------------------------------------------------- the payload


def _cite(key: str | None, seq: dict, refs: dict, template: str) -> dict | None:
    s = (seq.get("sources") or {}).get(key or "")
    if not s:
        return None
    ref = s["ref"]
    r = refs.get(ref, {})
    if ref == "ashrae-g36":
        label = f"Guideline 36-2021 §{s['section']}"
    elif ref == "library":
        label = "Our typical sequence"
    elif ref == "template":
        label = f"The {template} template"
    else:
        label = r.get("title", ref)
    return {"key": key, "ref": ref, "label": label, "title": s.get("title", ""), "section": s.get("section"),
            "url": r.get("url"), "access": r.get("access"),
            "file": f"knowledge_model/sequences/{seq['id']}.yaml"}


def _doc_cite(e: Entry, n: dict) -> dict:
    d = next((x for x in e.documents if x.id == n.get("document")), None)
    from .workspace import TYPE_LABELS
    label = f"{TYPE_LABELS.get(d.type, 'Document') if d else 'Document'}, p. {n.get('page')}"
    return {"key": None, "ref": "document", "label": label, "title": d.title if d else "", "document": n.get("document"),
            "page": n.get("page"), "url": (f"{d.url}#page={n.get('page')}" if d and d.url else None),
            "file": f"library/entries/{e.id}/{OWN}"}


def _layout(nodes: list[dict], wires: list[tuple[str, str]]) -> None:
    """Columns: inputs at 0; a block one right of the furthest block that feeds it; outputs in the last column.
    Rows (in slots, not always whole): inputs in the file's order; every later node as near as it can be to the middle
    of what feeds it, pushed down only as far as it must be not to overlap the one above, so wires stay short."""
    by_id = {n["id"]: n for n in nodes}
    preds: dict[str, list[str]] = {n["id"]: [] for n in nodes}
    for a, b in wires:
        preds[b].append(a)
    col: dict[str, int] = {}

    def block_col(nid: str) -> int:
        if nid not in col:
            col[nid] = 1 + max([block_col(p) for p in preds[nid] if by_id[p]["kind"] == "block"] or [0])
        return col[nid]

    for n in nodes:
        if n["kind"] == "input":
            col[n["id"]] = 0
        elif n["kind"] == "block":
            block_col(n["id"])
    last = max([c for i, c in col.items() if by_id[i]["kind"] == "block"] or [0]) + 1
    for n in nodes:
        if n["kind"] == "output":
            col[n["id"]] = last
    order = {n["id"]: i for i, n in enumerate(nodes)}
    row: dict[str, float] = {}
    for c in range(last + 1):
        here = [n for n in nodes if col[n["id"]] == c]
        if c == 0:
            for i, n in enumerate(here):
                row[n["id"]] = float(i)
            continue
        want = {}
        for n in here:
            src = [row[p] for p in preds[n["id"]] if p in row]
            want[n["id"]] = sum(src) / len(src) if src else 0.0
        at = 0.0
        for n in sorted(here, key=lambda n: (want[n["id"]], order[n["id"]])):
            y = max(want[n["id"]], at)
            row[n["id"]] = round(y, 2)
            at = y + 1
    for n in nodes:
        n["col"], n["row"] = col[n["id"]], row[n["id"]]


def _no_logic(e: Entry, why: str) -> dict:
    return {"available": False, "entry": e.id, "family": e.family, "template": e.template, "why": why}


def logic_payload(e: Entry, km, root: Path = LIBRARY_DIR, seq_dir: Path = SEQ_DIR) -> dict:
    """The entry's wiresheet (see the module's docstring), or {"available": False, "why": ...} for a family with no
    known sequence."""
    from .workspace import family_label
    if km.templates.get(e.template or "") is None:
        return _no_logic(e, f"The {family_label(e.family).lower()} family has no template yet, so the library knows no "
                            "typical sequence for it.")
    base = sequence_for(e.template, km, seq_dir)
    if base is None:
        return _no_logic(e, f"No typical sequence is written for the {e.template} template yet.")
    own = own_changes(e, root)
    seq, dropped_by_person = _apply(base, own)
    refs = _references()
    if own and (problems := check_sequence(seq, km, refs, f"{e.id}/{OWN}")):
        raise LogicError(problems)
    roles = bind(e, km)
    has_list = bool(e.points)

    # options: on when the point list has one of their roles, off when it has a list without them, unknown otherwise
    options = []
    state: dict[str, str] = {}
    for oid, o in (seq.get("options") or {}).items():
        hits = sorted({i for r in o["roles"] for i in roles.get(r, [])})
        s = "on" if hits else "off" if has_list else "unknown"
        if o.get("off_if") and (e.variant or {}).get(o["off_if"]):
            # the entry's variant.yaml (what its documents say the model is) wins over the point list
            s, hits = "off", []
        state[oid] = s
        options.append({"id": oid, "label": o["label"], "state": s, "without": o.get("without"),
                        "because": [e.points[i].name.replace("_", " ") if e.points[i].protocol == "template"
                                    else e.points[i].name for i in hits[:3]],
                        "source": _cite(o.get("source"), seq, refs, e.template)})

    def kept(n: dict) -> tuple[bool, bool]:
        """(drawn, only if fitted)"""
        o, u = n.get("option"), n.get("unless")
        if o and state[o] == "off":
            return False, False
        if u and state[u] == "on":
            return False, False
        return True, bool((o and state[o] == "unknown") or (u and state[u] == "unknown"))

    nodes: list[dict] = []
    values: dict[str, dict] = {}  # params, by id: shown in the blocks they feed
    dropped: list[dict] = []
    for kind in KINDS:
        for n in seq.get(kind) or []:
            draw, if_fitted = kept(n)
            if not draw:
                o = n.get("option") or n.get("unless")
                if kind == "blocks":
                    dropped.append({"id": n["id"], "label": n["label"], "method": "rule",
                                    "why": f"{(seq['options'][o]['label'])} is "
                                           f"{'not in' if n.get('option') else 'in'} its point list"})
                continue
            node = {"id": n["id"], "kind": KIND_OF[kind], "label": n["label"], "if_fitted": if_fitted,
                    "text": n.get("does") or n.get("what") or n.get("note") or "", "in": [],
                    "method": n.get("method", "rule")}
            if kind == "blocks":
                node.update(type=n["type"], type_label=BLOCK_TYPES[n["type"]])
            if kind in ("params", "blocks"):
                node["source"] = (_doc_cite(e, n) if node["method"] == "llm"
                                  else _cite(n.get("source"), seq, refs, e.template))
                if node["method"] == "llm":
                    node["confidence"] = n.get("confidence")
                if node["method"] == "human":
                    node.update(by=n.get("by"), date=str(n.get("date") or ""), why=n.get("why", ""))
            if kind == "params":
                node.update(value=n.get("value"), unit=n.get("unit", ""), note=n.get("note", ""))
            hits = _matches(n, e, roles, km) if kind in ("inputs", "outputs", "params") else []
            node["points"] = [{"i": i, "name": e.points[i].name.replace("_", " ") if e.points[i].protocol == "template"
                               else e.points[i].name, "object": e.points[i].object, "class": e.points[i].cls}
                              for i in hits]
            if kind in ("inputs", "outputs"):
                if n.get("from") == "system":
                    node["state"] = "system"
                elif hits:
                    node["state"] = "bound"
                elif not has_list:
                    node["state"] = "unknown"
                else:
                    node["state"] = "optional" if n.get("optional") else "missing"
                node["roles"] = list(n.get("roles", []))
            elif kind == "params":
                node["state"] = "set" if node["method"] == "human" else "on_unit" if hits else "typical"
                values[n["id"]] = node
                continue
            else:
                node["state"] = "block"
            nodes.append(node)
    here = {n["id"] for n in nodes}
    src = {n["id"]: n for k in KINDS for n in seq.get(k) or []}
    wires = []
    for n in nodes:
        ins = src[n["id"]].get("in", [])
        n["in"] = [s for s in ins if s in here]
        n["params"] = [{k: v for k, v in values[s].items() if k not in ("in", "kind", "if_fitted")}
                       for s in ins if s in values]
        wires += [(s, n["id"]) for s in n["in"]]
    # an output (or a block) whose every source was left out has nothing to draw from
    for n in [n for n in nodes if n["kind"] in ("output", "block") and src[n["id"]].get("in")
              and not n["in"] and not n["params"]]:
        nodes.remove(n)
    here = {n["id"] for n in nodes}
    wires = [(a, b) for a, b in wires if a in here and b in here]
    _layout(nodes, wires)
    for d in dropped_by_person:
        dropped.append({"id": d["id"], "label": next((b["label"] for b in base.get("blocks", [])
                                                     if b["id"] == d["id"]), d["id"]),
                        "method": d.get("method"), "by": d.get("by"), "why": d.get("why", "")})

    point_nodes = [n for n in nodes if n["kind"] in ("input", "output") and n["state"] != "system"]
    counts = {k: sum(n["state"] == k for n in point_nodes) for k in ("bound", "missing", "optional", "unknown")}
    counts.update(blocks=sum(n["kind"] == "block" for n in nodes), wires=len(wires),
                  system=sum(n["state"] == "system" for n in nodes))
    basis = _cite(seq["basis"], seq, refs, e.template)
    variant = None
    for o in options:
        if o["state"] == "off" and o["without"]:
            variant = o["without"] if not variant else f"{variant}; {o['without']}"
    return {
        "available": True, "entry": e.id, "family": e.family, "template": e.template,
        "sequence": {"id": seq["id"], "title": seq["title"], "about": " ".join(seq["about"].split()),
                     "basis": basis, "variant": variant, "file": f"knowledge_model/sequences/{seq['id']}.yaml",
                     "own_file": f"library/entries/{e.id}/{OWN}" if own else None},
        "point_list": has_list, "stand_in": e.kind == "representative",
        "options": options, "nodes": nodes, "wires": [{"from": a, "to": b} for a, b in wires],
        "columns": max(n["col"] for n in nodes) + 1 if nodes else 0,
        "rows": max(n["row"] for n in nodes) + 1 if nodes else 0,
        "dropped": dropped, "counts": counts,
        "methods": sorted({n["method"] for n in nodes if n["kind"] == "block"}
                          | {p["method"] for n in nodes for p in n["params"]}),
        # nothing here is a reading: the values are the sequence's typical, adjustable values
        "values": "typical",
    }
