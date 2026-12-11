"""Edit proposals from the agent (plan-delivery D4b, spec-agent §9): add, remove, swap a model, move a point, rename,
add a point. Nothing here writes to the graph until a person confirms.

    p = propose_add(store, km, tools, project, "heat exchanger", on="chilled water loop", person="ana")
    p["id"], p["summary"], p["ops"]                      a proposed fact: status proposed, method llm, a confidence
    decide(store, km, project, p["id"], "confirm", "ana", via="voice", heard="yes")   -> the graph changes now

A proposal is one row in `edit_proposals` (curator.py owns `proposals`: rules to save), with what it would change as a list of operations (`ops`). It waits in Review
(GET /api/projects/{site}/{input}/proposals, and in review.queue's API as `proposals`) and as a Confirm card in the
agent dock. Confirming applies its ops the way review.py applies a person's decision: method human, source review
(so no source rerun replaces it), confirmed_by human, with the proposal id and `assisted_by: agent` kept in
attrs.review. Rejecting writes nothing to the graph. A proposal is decided once.

Every proposal and every decision is an episode in the person's journal (journal.py, kind edit), once that person
agreed to be recorded.

Operations (`ops`), applied in order:
    add_node    {id, kind, class, label, attrs}          a new equipment or point
    add_edge    {src, rel, dst, attrs}                    a new link (hasPart, hasPoint, feeds…)
    reject_node {id}                                      a removal: the node and its links become rejected
    set_label   {id, label, before}                       a rename
    set_attrs   {id, attrs, before}                       a model swap: make, model, library entry
    move_point  {point, to, from}                         the point's hasPoint goes to another equipment (review.py)

The builders resolve names ("the chillers", "chilled water loop", "AHU-1") to node ids with the agent's graph tools,
and a class name ("heat exchanger") to a knowledge-model class, by rules. When a name is ambiguous or unknown they
raise ProposalError with what they found, so the agent asks instead of guessing.
"""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone

from . import journal
from .db.store import REVIEW, Store

KINDS = ("add", "remove", "swap_model", "move_point", "rename", "add_point",
         "sketch_unit", "sketch_link")  # D10: one unit or one link read from a sketch (sketch/propose.py)
YES = re.compile(r"(?i)\b(yes|yeah|yep|yup|sure|confirm(ed)?|go ahead|do it|ok(ay)?|please do|correct|approve[d]?|"
                 r"that'?s right|affirmative|sounds good)\b")
LIBRARY_ROOT = None  # the equipment library's folder (None: library/); tests point it at a copy
NO = re.compile(r"(?i)\b(no|nope|not|don'?t|do not|cancel|stop|wait|hold on|reject|but|maybe|change|instead)\b")

SCHEMA = """
CREATE TABLE IF NOT EXISTS edit_proposals (
    id          TEXT PRIMARY KEY,
    project     TEXT NOT NULL,
    kind        TEXT NOT NULL,
    summary     TEXT NOT NULL,
    ops         TEXT NOT NULL DEFAULT '[]',     -- JSON list of operations (module docstring)
    detail      TEXT NOT NULL DEFAULT '{}',     -- JSON: what the agent was asked, what it resolved, library match
    status      TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed', 'confirmed', 'rejected')),
    method      TEXT NOT NULL DEFAULT 'llm',    -- who proposed: llm (the agent's model) or rule
    confidence  REAL NOT NULL DEFAULT 0.5,
    source      TEXT NOT NULL DEFAULT 'agent',  -- agent (text) or voice
    source_ref  TEXT NOT NULL DEFAULT '',       -- the conversation, the utterance
    person      TEXT NOT NULL DEFAULT '',       -- who asked for it
    created_at  TEXT NOT NULL,
    decided_by  TEXT,
    decided_at  TEXT,
    decided_via TEXT,                           -- click, voice, text
    heard       TEXT                            -- the spoken or typed words that confirmed it
);
CREATE INDEX IF NOT EXISTS edit_proposals_project ON edit_proposals (project, status);
"""


class ProposalError(ValueError):
    """The request cannot become a proposal as asked (unknown name, ambiguous, not allowed). `candidates` lists what
    was found, so the agent can ask the person which one."""

    def __init__(self, message: str, candidates: list[dict] | None = None):
        super().__init__(message)
        self.candidates = candidates or []


def ensure_schema(store: Store) -> None:
    try:
        store.conn.execute("SELECT 1 FROM edit_proposals LIMIT 0")
    except sqlite3.OperationalError:
        store.conn.executescript(SCHEMA)
    except Exception:  # noqa: BLE001 - Postgres raises its own error type for a missing table
        store.conn.rollback() if hasattr(store.conn, "rollback") else None
        store.conn.executescript(SCHEMA)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row(r) -> dict:
    d = dict(r)
    d["ops"] = json.loads(d["ops"] or "[]")
    d["detail"] = json.loads(d["detail"] or "{}")
    return d


# reading ----------------------------------------------------------------------------------------------------------

def get(store: Store, pid: str) -> dict | None:
    ensure_schema(store)
    r = store.conn.execute("SELECT * FROM edit_proposals WHERE id = ?", (pid,)).fetchone()
    return _row(r) if r else None


def listing(store: Store, project: str, status: str | None = "proposed", limit: int = 200) -> list[dict]:
    ensure_schema(store)
    q, args = "SELECT * FROM edit_proposals WHERE project = ?", [project]
    if status:
        q, args = q + " AND status = ?", args + [status]
    return [_row(r) for r in store.conn.execute(q + " ORDER BY created_at DESC LIMIT ?", (*args, limit))]


def is_yes(words: str | None) -> bool:
    """A clear yes, and no 'no' in the same words ("yes, but wait" is not a yes)."""
    return bool(words) and bool(YES.search(words)) and not NO.search(words)


# resolving names (rules, no model) --------------------------------------------------------------------------------

_PLURAL = re.compile(r"(?i)(?<=[a-z])(es|s)$")
_FILLER = re.compile(r"(?i)\b(the|all|every|everything|each|of|on|a|an|this|that|these|those|new|one|unit|units)\b")
CLASS_WORDS = {  # spoken words that name a class differently from Brick
    "loop": "Water_System", "plant": "Water_System", "chw": "Chilled_Water_System", "hhw": "Hot_Water_System",
    "hx": "Heat_Exchanger", "ahu": "Air_Handling_Unit", "air handler": "Air_Handling_Unit", "vav": "VAV",
    "fcu": "Fan_Coil_Unit", "rtu": "Rooftop_Unit", "exhaust fan": "Exhaust_Fan", "tower": "Cooling_Tower",
    "chilled water loop": "Chilled_Water_System", "hot water loop": "Hot_Water_System",
    "condenser water loop": "Condenser_Water_System",
}


def _words(text: str) -> str:
    return " ".join(_FILLER.sub(" ", text.replace("_", " ")).split()).strip()


def class_of(km, text: str, kind: str | None = None) -> str | None:
    """A knowledge-model class for spoken words: "heat exchanger" -> Heat_Exchanger, "chillers" -> Chiller,
    "supply air temperature sensor" -> Supply_Air_Temperature_Sensor. None when nothing fits."""
    if not text:
        return None
    if text in km.classes and (kind is None or km.classes[text].kind in _kinds(kind)):
        return text
    w = _words(text).lower()
    if w in CLASS_WORDS and CLASS_WORDS[w] in km.classes:
        return CLASS_WORDS[w]
    cands = [w, " ".join(_PLURAL.sub("", x) for x in w.split())]
    by_key = {c.lower().replace("_", " "): c for c, i in km.classes.items() if kind is None or i.kind in _kinds(kind)}
    for c in cands:
        if c in by_key:
            return by_key[c]
    for c in cands:  # every word in the class name, shortest class first ("exhaust fan" -> Exhaust_Fan)
        ws = c.split()
        hits = sorted((k for k in by_key if all(x in k.split() for x in ws)), key=len)
        if hits:
            return by_key[hits[0]]
    for c in cands:  # the most specific class whose words were all said ("chilled water supply flow sensor" ->
        ws = set(c.split())  # Chilled_Water_Flow_Sensor when there is no supply-flow class)
        hits = sorted((k for k in by_key if len(k.split()) > 1 and set(k.split()) <= ws),
                      key=lambda k: (-len(k.split()), k))
        if hits:
            return by_key[hits[0]]
    return None


def close_classes(km, text: str, kind: str | None = None, n: int = 5) -> list[dict]:
    """Classes sharing the most words with `text`, for the agent to offer when nothing fits exactly."""
    ws = {_PLURAL.sub("", w) for w in _words(text).lower().split()}
    scored = []
    for c, i in km.classes.items():
        if kind and i.kind not in _kinds(kind):
            continue
        cw = set(c.lower().split("_"))
        if hit := len(ws & cw):
            scored.append((-hit, len(cw), c))
    return [{"class": c} for _, _, c in sorted(scored)[:n]]


def many(text: str) -> bool:
    """Does the person mean several ("the chillers", "all VAVs", "every pump")?"""
    words = (text or "").lower().split()
    return any(x in ("all", "every", "each", "both") for x in words) or bool(
        words and re.search(r"[a-z]{2,}s$", words[-1]) and not re.search(r"\d", words[-1]))


_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                    "fourteen fifteen sixteen seventeen eighteen nineteen".split())} | {"oh": 0}
_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
# a unit said in words, and the tag prefix it is written with ("chiller 2" is CH-2, "air handler two" is AHU-2)
SPOKEN_TAGS = [(r"air[- ]?handl\w*(?:[- ]unit)?|air[- ]?handling[- ]unit", "AHU"), (r"chillers?", "CH"),
               (r"cooling[- ]towers?|towers?", "CT"), (r"boilers?", "B"), (r"exhaust[- ]fans?", "EF"),
               (r"heat[- ]exchangers?", "HX"), (r"fan[- ]coils?(?:[- ]units?)?", "FCU"),
               (r"roof[- ]?top[- ]units?", "RTU")]
TERMINAL_WORDS = re.compile(r"(?i)\b(zones?|vav|box(es)?|terminal|rooms?|spaces?)\b")


def number_words(text: str) -> str:
    """Spoken numbers as digits, each group kept apart: "one two seventy two" -> "1 2 72", "two" -> "2"."""
    toks, out, i = re.split(r"[\s]+", text.replace("-", " - ")), [], 0
    word = lambda k: toks[k].strip(",.?!").lower()  # noqa: E731
    while i < len(toks):
        t = word(i)
        if t in _TENS:
            v = _TENS[t]
            if i + 1 < len(toks) and word(i + 1) in _ONES and 0 < _ONES[word(i + 1)] < 10:
                v += _ONES[word(i + 1)]
                i += 1
            out.append(str(v))
        elif t in _ONES:
            out.append(str(_ONES[t]))
        else:
            out.append(toks[i])
        i += 1
    return re.sub(r"\s*-\s*", "-", " ".join(out))


def spoken(tools, text: str) -> list[dict]:
    """A unit named the way people say it, when its written name is not in the words: "chiller 2" -> CH-2, "air
    handler two" -> AHU-2, "zone 1-2-72" / "zone one two seventy two" / "zone 1 272" -> VAV 1-2-72 (a terminal unit
    whose name has the same digits). Rules only; [] when nothing or several fit."""
    t = number_words(text)
    nums = re.findall(r"\d+", t)
    if not nums:
        return []
    eqs = [n for n in tools.tree.by_id.values() if n.kind == "equipment"]
    short = lambda n: re.sub(r"^(Airside|Waterside|Utility Bills) ", "", n.label or "")  # noqa: E731
    out = lambda hits: [{"id": n.id, "name": n.label, "class": n.cls, "kind": n.kind} for n in hits]  # noqa: E731
    if TERMINAL_WORDS.search(t):
        digits = "".join(nums)
        hits = [n for n in eqs if (n.attrs.get("template") in ("vav", "fcu") or re.match(
            r"(?i)(vav|dd|fvav|fcu|box)\b", short(n))) and re.sub(r"\D", "", short(n)) == digits]
        if len(hits) == 1:
            return out(hits)
    for pattern, tag in SPOKEN_TAGS:
        if len(nums) == 1 and re.search(rf"(?i)\b(?:{pattern})\b", t):
            want = re.compile(rf"(?i)^{tag}[- ]?0*{int(nums[0])}$")
            hits = [n for n in eqs if want.match(short(n))]
            if len(hits) == 1:
                return out(hits)
    return []


def _kinds(kind: str) -> tuple[str, ...]:
    return {"equipment": ("equipment", "system"), "point": ("point",)}.get(kind, (kind,))


def resolve(tools, km, text: str, kind: str = "equipment", many: bool = False) -> list[dict]:
    """Nodes a spoken name means: an id as is; a name or tag ("AHU-1", "VAV 1-2-14"); a class, plural for all of them
    ("the chillers" -> CH-1, CH-2, CH-3). Raises ProposalError when nothing matches, or when one was wanted and
    several match equally."""
    text = (text or "").strip()
    if not text:
        raise ProposalError(f"Which {kind}?")
    if text in tools.tree.by_id:
        n = tools.tree.by_id[text]
        return [{"id": n.id, "name": n.label, "class": n.cls, "kind": n.kind}]
    plain = _words(text)
    if not plain:  # "all", "the", "everything": never every node in the project
        raise ProposalError(f"Which {kind}? Say a name or a kind, for example “the chillers”.")
    found = tools.find_nodes(plain, kind=kind if kind != "equipment" else "", limit=50)["nodes"]
    found = [f for f in found if f["kind"] in _kinds(kind)]
    if not found and kind == "equipment" and (said := spoken(tools, text)):
        return said
    if not found and (cls := class_of(km, plain, kind)):
        found = [f for f in tools.find_nodes("", cls=cls, limit=200)["nodes"] if f["kind"] in _kinds(kind)]
        many = many or bool(_PLURAL.search(plain.split()[-1])) or "all" in text.lower().split()
    if not found:
        raise ProposalError(f"No {kind} called “{text}” in this project.")
    if len(found) > 1 and not many:
        exact = [f for f in found if f["name"].lower().replace(" ", "") == plain.lower().replace(" ", "")]
        if len(exact) == 1:
            return exact
        # a system and its parts both match "chilled water": the whole system first
        systems = [f for f in found if f["kind"] == "system" or (f.get("class") or "").endswith(("_System", "_Loop"))]
        if len(systems) == 1:
            return systems
        raise ProposalError(f"“{text}” matches {len(found)} {kind}s; which one?", found[:8])
    return [{"id": f["id"], "name": f["name"], "class": f["class"], "kind": f["kind"]} for f in found]


def _next_tag(tools, cls: str, km) -> str:
    """The next free tag for a class in this project: HX-1, HX-2 exist -> HX-3; none -> the class initials, -1."""
    labels = [n.label for n in tools.tree.by_id.values() if n.cls and km.is_a(n.cls, cls)] if cls in km.classes else []
    prefix, nums = None, []
    for lb in labels:
        if m := re.match(r"^([A-Za-z]+)[- ]?0*(\d+)", lb):
            prefix = prefix or m.group(1).upper()
            if m.group(1).upper() == prefix:
                nums.append(int(m.group(2)))
    if not prefix:
        prefix = "".join(w[0] for w in cls.split("_") if w)[:4].upper() or "EQ"
    return f"{prefix}-{max(nums, default=0) + 1}"


# making a proposal ------------------------------------------------------------------------------------------------

def propose(store: Store, project: str, kind: str, summary: str, ops: list[dict], *, person: str = "",
            detail: dict | None = None, confidence: float = 0.6, method: str = "llm", source: str = "agent",
            source_ref: str = "") -> dict:
    if kind not in KINDS:
        raise ProposalError(f"unknown proposal kind {kind}; known: {', '.join(KINDS)}")
    if not ops:
        raise ProposalError("nothing to change")
    ensure_schema(store)
    pid = "prop-" + uuid.uuid4().hex[:10]
    with store.conn:
        store.conn.execute(
            "INSERT INTO edit_proposals (id, project, kind, summary, ops, detail, status, method, confidence, source,"
            " source_ref, person, created_at) VALUES (?, ?, ?, ?, ?, ?, 'proposed', ?, ?, ?, ?, ?, ?)",
            (pid, project, kind, summary, json.dumps(ops), json.dumps(detail or {}, default=str), method,
             round(confidence, 3), source, source_ref, person or "", _now()))
    journal.record(store, "edit", person, f"Proposed: {summary}", {"proposal": pid, "kind": kind, "ops": ops,
                   "detail": detail or {}, "via": source}, project=project, action="propose")
    return get(store, pid)


def propose_add(store, km, tools, project, what: str, on: str = "", label: str = "", **kw) -> dict:
    """A new piece of equipment, of the class `what` names, as a part of `on` (a system, loop or unit) when given."""
    cls = class_of(km, what, "equipment")
    if not cls:
        raise ProposalError(f"No equipment class in the knowledge model for “{what}”.",
                            close_classes(km, what, "equipment"))
    parent = resolve(tools, km, on, "equipment")[0] if on else None
    tag = (label or "").strip() or _next_tag(tools, cls, km)
    nid = f"{parent['id']}/{tag}" if parent else f"eq:{tag}"
    if nid in tools.tree.by_id:
        raise ProposalError(f"{tag} already exists here.", [{"id": nid, "name": tag}])
    ops = [{"op": "add_node", "id": nid, "kind": "equipment", "class": cls, "label": tag,
            "attrs": {"added_by": "agent proposal"}}]
    if parent:
        ops.append({"op": "add_edge", "src": parent["id"], "rel": "hasPart", "dst": nid, "attrs": {}})
    summary = f"Add {tag} ({cls.replace('_', ' ')})" + (f" on {parent['name']}" if parent else "")
    return propose(store, project, "add", summary, ops, detail={"asked": {"what": what, "on": on, "label": label},
                   "class": cls, "parent": parent}, **kw)


def propose_add_point(store, km, tools, project, equipment: str, what: str, label: str = "", **kw) -> dict:
    """A new point on an equipment, of the class `what` names (e.g. "supply air temperature sensor")."""
    eq = resolve(tools, km, equipment, "equipment")[0]
    cls = class_of(km, what, "point")
    if not cls:
        raise ProposalError(f"No point class in the knowledge model for “{what}”; close ones are listed.",
                            close_classes(km, what, "point"))
    tag = (label or "").strip() or cls.replace("_", " ")
    nid = f"pt:{eq['id'].removeprefix('eq:')}/{tag}"
    if nid in tools.tree.by_id:
        raise ProposalError(f"{eq['name']} already has a point {tag}.", [{"id": nid, "name": tag}])
    ops = [{"op": "add_node", "id": nid, "kind": "point", "class": cls, "label": tag, "attrs": {"added_by": "agent proposal"}},
           {"op": "add_edge", "src": eq["id"], "rel": "hasPoint", "dst": nid, "attrs": {}}]
    return propose(store, project, "add_point", f"Add point {tag} ({cls.replace('_', ' ')}) on {eq['name']}", ops,
                   detail={"asked": {"equipment": equipment, "what": what, "label": label}, "class": cls,
                           "equipment": eq}, **kw)


def propose_remove(store, km, tools, project, target: str, **kw) -> dict:
    """Remove equipment or points (they become rejected, with their links; nothing is deleted)."""
    nodes = resolve(tools, km, target, "equipment", many=many(target)) if not target.startswith("pt:") else \
        resolve(tools, km, target, "point")
    ops = [{"op": "reject_node", "id": n["id"]} for n in nodes]
    left = sum(len(tools.describe(n["id"]).get("points", [])) for n in nodes if n["kind"] != "point")
    names = ", ".join(n["name"] for n in nodes[:6]) + ("…" if len(nodes) > 6 else "")
    return propose(store, project, "remove", f"Remove {names}", ops,
                   detail={"asked": target, "nodes": nodes, "points_left_without_equipment": left}, **kw)


def propose_rename(store, km, tools, project, target: str, new_label: str, **kw) -> dict:
    n = resolve(tools, km, target, "equipment")[0] if not target.startswith("pt:") else resolve(tools, km, target, "point")[0]
    new_label = new_label.strip()
    if not new_label or new_label == n["name"]:
        raise ProposalError("Say the new name.")
    return propose(store, project, "rename", f"Rename {n['name']} to {new_label}",
                   [{"op": "set_label", "id": n["id"], "label": new_label, "before": n["name"]}],
                   detail={"asked": {"target": target, "new_label": new_label}, "node": n}, **kw)


def propose_move_point(store, km, tools, project, point: str, to: str, **kw) -> dict:
    pts = resolve(tools, km, point, "point", many=many(point))
    eq = resolve(tools, km, to, "equipment")[0]
    ops = []
    for p in pts:
        cur =tools._equipment_of(tools.tree.by_id[p["id"]])
        if cur is not None and cur.id == eq["id"]:
            continue
        ops.append({"op": "move_point", "point": p["id"], "to": eq["id"], "from": cur.id if cur else None})
    if not ops:
        raise ProposalError(f"Already on {eq['name']}.")
    names = ", ".join(p["name"] for p in pts[:4]) + ("…" if len(pts) > 4 else "")
    return propose(store, project, "move_point", f"Move {names} to {eq['name']}", ops,
                   detail={"asked": {"point": point, "to": to}, "points": pts, "to": eq}, **kw)


def library_match(make: str, model: str, family_cls: str | None = None) -> dict:
    """The D2 library's entry for a make and model, as a small dict; `entry` is None when the library has none."""
    from .equipment_library.catalog import LIBRARY_DIR, load_library
    try:
        lib = load_library(LIBRARY_ROOT or LIBRARY_DIR, validate=False)
    except Exception as e:  # noqa: BLE001 - a broken library must not stop the proposal; it says why
        return {"entry": None, "why": f"the equipment library did not load: {e}"}
    m = lib.manufacturer(make)
    e = lib.find(make, model)
    if e is None and not m:
        return {"entry": None, "make": make, "model": model,
                "why": f"{make} is not a manufacturer the library knows yet"}
    if e is None:
        return {"entry": None, "make": m.name, "model": model,
                "why": f"no {m.name} {model} in the library yet: confirming files it as a library entry to approve "
                       f"(D2's library_seek can then read its documents and point list)"}
    return {"entry": e.id, "make": e.manufacturer, "model": model, "model_family": e.model_family,
            "status": e.status, "brick_class": e.brick_class, "family": e.family, "points": len(e.points),
            "point_classes": sorted({p.cls for p in e.points if p.cls})}


def propose_swap_model(store, km, tools, project, target: str, make: str, model: str = "", **kw) -> dict:
    """Swap the make and model of equipment ("the chillers" for "Carrier 30XV"), checked against the D2 library."""
    if not model and " " in make.strip():
        make, model = make.strip().split(" ", 1)
    if not make or not model:
        raise ProposalError("Say the make and the model, for example Carrier 30XV.")
    nodes = resolve(tools, km, target, "equipment", many=many(target))
    lib = library_match(make, model)
    if lib.get("brick_class") and len(nodes) > 1:  # a chiller model goes on chillers, not on everything that matched
        fits = [n for n in nodes if n.get("class") and (km.is_a(n["class"], lib["brick_class"])
                                                         or km.is_a(lib["brick_class"], n["class"]))]
        if not fits:
            raise ProposalError(f"{lib.get('make') or make} {model} is a {lib['brick_class'].replace('_', ' ')}, "
                                f"and none of {', '.join(n['name'] for n in nodes[:4])} is one.", nodes[:8])
        nodes = fits
    ops = []
    for n in nodes:
        data = tools.tree.by_id[n["id"]].attrs if n["id"] in tools.tree.by_id else {}
        before = {k: data.get(k) for k in ("make", "model", "library_entry")}
        after = {"make": lib.get("make") or make, "model": model, "library_entry": lib.get("entry")}
        ops.append({"op": "set_attrs", "id": n["id"], "attrs": after, "before": before})
    mismatch = [n["name"] for n in nodes if lib.get("brick_class") and n.get("class")
                and not km.is_a(n["class"], lib["brick_class"]) and not km.is_a(lib["brick_class"], n["class"])]
    names = ", ".join(n["name"] for n in nodes[:6]) + ("…" if len(nodes) > 6 else "")
    summary = f"Swap {names} to {lib.get('make') or make} {model}"
    detail = {"asked": {"target": target, "make": make, "model": model}, "nodes": nodes, "library": lib,
              "class_mismatch": mismatch}
    return propose(store, project, "swap_model", summary, ops, detail=detail,
                   confidence=0.8 if lib.get("entry") else 0.5, **{k: v for k, v in kw.items() if k != "confidence"})


# deciding ---------------------------------------------------------------------------------------------------------

def decide(store: Store, km, project: str, pid: str, decision: str, person: str, via: str = "click",
           heard: str = "") -> dict:
    """A person confirms or rejects a proposal. Confirm applies its ops (method human, source review); reject writes
    nothing to the graph. A spoken or typed confirmation must be a clear yes (`heard`), never the model's own call."""
    p = get(store, pid)
    if p is None or p["project"] != project:
        raise ProposalError(f"No proposal {pid} in {project}.")
    if p["status"] != "proposed":
        raise ProposalError(f"{pid} was already {p['status']} by {p['decided_by']}.")
    if decision not in ("confirm", "reject"):
        raise ProposalError("confirm or reject")
    if not (person or "").strip():
        raise ProposalError("say who decides")
    if decision == "confirm" and via in ("voice", "text") and not is_yes(heard):
        raise ProposalError(f"A {via} confirmation needs a clear yes from the person; heard “{heard}”.")
    applied = _apply(store, km, project, p, person) if decision == "confirm" else []
    status = "confirmed" if decision == "confirm" else "rejected"
    with store.conn:
        store.conn.execute("UPDATE edit_proposals SET status = ?, decided_by = ?, decided_at = ?, decided_via = ?, heard = ?"
                           " WHERE id = ?", (status, person, _now(), via, heard or None, pid))
    # D5: the decision in the person's journal (once they agreed); a confirm is a signed edit, so the same edit
    # confirmed twice in a project comes back as "Save this as a rule?" (memory_hooks, curator)
    from . import memory_hooks
    res = memory_hooks.action(store, "edit", person,
                              f"{'Confirmed' if status == 'confirmed' else 'Rejected'}: {p['summary']}",
                              project=project, action=decision, km=km,
                              detail={"proposal": pid, "kind": p["kind"], "via": via, "heard": heard,
                                      "applied": applied},
                              rule=rule_of(p) if status == "confirmed" else None)
    out = get(store, pid)
    out["applied"] = applied
    out["asks"] = res.get("asks") or []
    return out


def rule_of(p: dict) -> dict | None:
    """A confirmed proposal as a condition and a result, by class, so the same edit on another unit of the same kind
    counts as the same edit ("chillers here are Carrier 30XV", "chilled water plants get a heat exchanger").
    None when the proposal has no class to key on."""
    d, k = p.get("detail") or {}, p["kind"]
    cls = lambda n: (n or {}).get("class")  # noqa: E731
    classes = lambda ns: sorted({cls(n) for n in ns or [] if cls(n)})  # noqa: E731
    if k == "add" and d.get("class"):
        return {"area": "agent_add", "when": {"part_of": cls(d.get("parent"))}, "then": {"add": d["class"]}}
    if k == "add_point" and d.get("class") and cls(d.get("equipment")):
        return {"area": "agent_add_point", "when": {"equipment": cls(d["equipment"])}, "then": {"add_point": d["class"]}}
    if k == "swap_model" and classes(d.get("nodes")):
        lib = d.get("library") or {}
        asked = d.get("asked") or {}
        return {"area": "equipment_model", "when": {"class": classes(d["nodes"])},
                "then": {"make": lib.get("make") or asked.get("make"), "model": asked.get("model")}}
    if k == "move_point" and classes(d.get("points")) and cls(d.get("to")):
        return {"area": "point_equipment", "when": {"point_class": classes(d["points"])},
                "then": {"equipment_class": cls(d["to"])}}
    if k == "remove" and classes(d.get("nodes")):
        return {"area": "agent_remove", "when": {"class": classes(d["nodes"])}, "then": {"remove": True}}
    if k == "rename" and d.get("node"):
        return {"area": "naming", "when": {"class": cls(d["node"]), "name": d["node"].get("name")},
                "then": {"name": (d.get("asked") or {}).get("new_label")}}
    return None


def _review_attrs(person: str, p: dict, extra: dict | None = None) -> dict:
    return {"review": {"action": f"agent_{p['kind']}", "by": person, "at": _now(), "proposal": p["id"],
                       "assisted_by": "agent", "via": p["source"], **(extra or {})}}


def _apply(store: Store, km, project: str, p: dict, person: str) -> list[str]:
    from . import review
    rev = "(SELECT COALESCE(MAX(revision), 0) FROM runs WHERE project = ?)"
    ref = f"{p['kind']} by {person} ({p['id']})"
    done = []
    with store.conn:
        for op in p["ops"]:
            kind = op["op"]
            if kind == "add_node":
                attrs = {**op.get("attrs", {}), **_review_attrs(person, p)}
                if km is not None and op.get("class") and op["class"] not in km.classes:
                    raise ProposalError(f"{op['class']} is not a class in the knowledge model")
                store.conn.execute(
                    "INSERT INTO nodes (project, id, kind, label, class, source_file, source_ref, method, confidence,"
                    f" status, revision, attrs, source, confirmed_by) VALUES (?, ?, ?, ?, ?, 'review', ?, 'human', 1.0,"
                    f" 'confirmed', {rev}, ?, ?, 'human')",
                    (project, op["id"], op["kind"], op["label"], op.get("class"), ref, project, json.dumps(attrs),
                     REVIEW))
                done.append(f"added {op['label']}")
            elif kind == "add_edge":
                for end in (op["src"], op["dst"]):  # both ends in the graph (added above, or confirmed before)
                    r = store.conn.execute("SELECT status FROM nodes WHERE project = ? AND id = ?",
                                           (project, end)).fetchone()
                    if r is None or r["status"] == "rejected":
                        raise ProposalError(f"{end} is not in the graph: confirm it first")
                attrs = {**op.get("attrs", {}), **_review_attrs(person, p)}
                store.conn.execute(
                    "INSERT INTO edges (project, src, rel, dst, source_file, source_ref, method, confidence, status,"
                    f" revision, attrs, source, confirmed_by) VALUES (?, ?, ?, ?, 'review', ?, 'human', 1.0, 'confirmed',"
                    f" {rev}, ?, ?, 'human') ON CONFLICT (project, src, rel, dst) DO UPDATE SET method = 'human',"
                    " status = 'confirmed', confidence = 1.0, attrs = excluded.attrs, source = excluded.source,"
                    " confirmed_by = 'human', source_file = 'review', source_ref = excluded.source_ref",
                    (project, op["src"], op["rel"], op["dst"], ref, project, json.dumps(attrs), REVIEW))
                done.append(f"linked {op['src']} {op['rel']} {op['dst']}")
            elif kind in ("reject_node", "set_label", "set_attrs"):
                r = store.conn.execute("SELECT * FROM nodes WHERE project = ? AND id = ?", (project, op["id"])).fetchone()
                if r is None:
                    raise ProposalError(f"{op['id']} is no longer in the graph")
                attrs = json.loads(r["attrs"] or "{}")
                previous = {"label": r["label"], "class": r["class"], "method": r["method"], "status": r["status"],
                            "source": r["source"], "confidence": r["confidence"]}
                if kind == "set_attrs":
                    previous["attrs"] = {k: attrs.get(k) for k in op["attrs"]}
                    attrs.update({k: v for k, v in op["attrs"].items()})
                attrs.update(_review_attrs(person, p, {"previous": previous}))
                label = op["label"] if kind == "set_label" else r["label"]
                status = "rejected" if kind == "reject_node" else "confirmed"
                store.conn.execute(
                    "UPDATE nodes SET label = ?, method = 'human', status = ?, attrs = ?, source_file = 'review',"
                    " source_ref = ?, source = ?, confirmed_by = ? WHERE project = ? AND id = ?",
                    (label, status, json.dumps(attrs), ref, REVIEW, "human" if status == "confirmed" else None,
                     project, op["id"]))
                if kind == "reject_node":
                    store.conn.execute(
                        "UPDATE edges SET method = 'human', status = 'rejected', source = ?, confirmed_by = NULL,"
                        " source_file = 'review', source_ref = ? WHERE project = ? AND (src = ? OR dst = ?)"
                        " AND rel != 'hasPoint'", (REVIEW, ref, project, op["id"], op["id"]))
                done.append(f"removed {r['label']}" if kind == "reject_node" else
                            f"renamed {r['label']} to {label}" if kind == "set_label" else
                            f"set {', '.join(f'{k} {v}' for k, v in op['attrs'].items() if v)} on {r['label']}")
    moves: dict[str, list[str]] = {}
    for op in p["ops"]:
        if op["op"] == "move_point":
            moves.setdefault(op["to"], []).append(op["point"])
    for to, pts in moves.items():
        review.move_points(store, project, pts, to, person)
        done.append(f"moved {len(pts)} point{'s' if len(pts) != 1 else ''} to {to}")
    if p["kind"] == "swap_model":
        lib = p["detail"].get("library") or {}
        if not lib.get("entry") and lib.get("make") and lib.get("model"):
            if eid := _library_stub(lib["make"], lib["model"], p, person):
                done.append(f"filed library entry {eid} to approve")
    return done


def _library_stub(make: str, model: str, p: dict, person: str) -> str | None:
    """A swap to a make and model the library does not have yet: a proposed entry (make and model only) for a person
    to approve in the Equipment library, where library_seek can read its documents."""
    from .equipment_library.catalog import LIBRARY_DIR, Entry, load_library, slug, write_entry
    try:
        lib = load_library(LIBRARY_ROOT or LIBRARY_DIR, validate=False)
        eid = slug(make, model)
        if eid in lib.entries:
            return eid
        nodes = p["detail"].get("nodes") or []
        cls = next((n.get("class") for n in nodes if n.get("class")), "Equipment")
        family = next((f for f, info in lib.families.items() if info.get("brick_class") == cls), cls.lower())
        e = Entry(id=eid, kind="model", manufacturer=make, family=family, model_family=model, brick_class=cls,
                  template=lib.families.get(family, {}).get("template"),
                  model_codes=[model.replace(" ", "") + "*"], status="proposed",
                  proposed_by={"method": "human", "job": "agent swap", "date": _now()[:10], "proposal": p["id"],
                               "by": person},
                  seen_in=[{"project": p["project"], "unit": n.get("name")} for n in nodes],
                  notes=f"Filed when {person} confirmed {p['id']}: {p['summary']}. No documents or point list yet.")
        write_entry(e, lib.root)
        return eid
    except Exception:  # noqa: BLE001 - the swap stands; the library entry can be added by hand
        return None
