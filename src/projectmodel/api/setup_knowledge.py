"""The guided setup's last steps, as in Streamlit (views/add_building.py): what people know that no document says, and
the parts of Review the React app did not have yet.

    GET    /api/setup/{slug}/knowledge                 rules (tag prefixes, point terms), notes, what to ask, the
                                                       classes and targets to choose from, the steps read before the
                                                       latest rule
    POST   /api/setup/{slug}/knowledge/tag             {prefix, cls, family, terminal}   a rule: changes the reading
    POST   /api/setup/{slug}/knowledge/term            {phrase, cls}                     a rule: changes the reading
    POST   /api/setup/{slug}/knowledge/note            {target, topic, body, author}     a note: travels with the graph
    DELETE /api/setup/{slug}/knowledge/{kind}/{index}  remove one (kind: tags, terms, notes)
    GET    /api/setup/{slug}/knowledge.yaml            all of it as YAML, the shape the upload takes
    POST   /api/setup/{slug}/knowledge/file            a file: YAML is added as it is; any other file is read by a
                                                       model that proposes rules and notes, each with its quote
    POST   /api/setup/{slug}/knowledge/proposals       {items: [{kind, row}]}  add the proposals the person ticked
    GET    /api/setup/{slug}/waiting                   facts nobody contradicted that wait for the expert, in two
                                                       groups: two documents agree, one document only
    POST   /api/setup/{slug}/waiting/accept            {ids}  accept a group in one click (the person's decision)
    GET    /api/setup/{slug}/spotcheck                 when the reader was sure, was it right (spot checks answered)
    GET    /api/setup/{slug}/export.json               the building's knowledge graph with provenance, to download

Every addition and every bulk accept goes in the person's journal through the memory hook (memory_hooks.action, D5);
a rule is a signed edit, so the same rule added on two buildings is proposed as a shared one.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from .. import memory_hooks
from ..db.store import Store
from ..intake import knowledge, spotcheck, twin
from ..intake.model import building
from ..intake.publish import project_id as intake_project
from ..intake.steps import STEPS
from ..knowledge_model import shared_knowledge_model
from ..notes import TOPICS
from .auth import User, current_user
from .deps import store
from .setup import _lock, _open, _saved

router = APIRouter(prefix="/api/setup", tags=["setup"])


def _hook(s: Store, user: User, it, action: str, summary: str, detail: dict, rule: dict | None = None,
          kind: str = "teach") -> list:
    """The person's change in their journal (D5): what they taught is a "teach" episode, a bulk accept a
    "setup_answer" one. Returns the "save as a rule?" asks it raised. Never blocks the change."""
    try:
        return memory_hooks.action(s, kind, user.email, summary, project=intake_project(it), action=action,
                                   detail=detail, rule=rule).get("asks", [])
    except Exception:  # noqa: BLE001
        return []


def _prompts(b: dict) -> list[dict]:
    """What to ask the people who know the building, from what the graph holds (add_building.prompts)."""
    out = [{"target": "building", "topic": "operations", "question": "How is the building really run? Schedules, "
            "overrides, seasons, what the operators change by hand."},
           {"target": "building", "topic": "history",
            "question": "What was replaced, added or abandoned since the drawings were made?"}]
    fams: dict[str, list] = {}
    for n, e in sorted(b["equip"].items()):
        fams.setdefault(e["family"], []).append((n, e))
    for fam, units in fams.items():
        n, e = units[0]
        name = twin.FAMILY_NAME.get(fam) or fam or "Other unit"  # a unit read without a family (Streamlit failed)
        plural = f"{name}{'es' if name.endswith(('x', 's')) else 's'}"
        out.append({"target": f"unit:{n}", "topic": "maintenance", "question": f"{plural} ({len(units)}): any unit "
                    f"with a known fault, a quirk, or points that are unused? Start with {e['tag']}."})
    if b["equip"]:
        out.append({"target": "building", "topic": "naming", "question": "Any names the documents and the BMS use "
                    "differently (abbreviations, renumbered units, the contractor's own habits)?"})
    return out[:7]


def _targets(b: dict) -> dict[str, str]:
    t = {"building": "the whole building"}
    t |= {f"unit:{n}": e["tag"] for n, e in sorted(b["equip"].items())}
    t |= {f"room:{r['number']}": f"room {r['number']} {r['name']}".strip() for r in b["rooms"]}
    return t


def _late(it) -> list[str]:
    """The steps read before the latest rule: reading them again applies it."""
    return [s.id for s in STEPS[:-1] if it.done(s.id) and knowledge.rules_at(it) > it.read_at(s.id)]


def _classes() -> dict[str, list[str]]:
    km = shared_knowledge_model()
    return {"equipment": km.by_kind("equipment"), "point": km.by_kind("point")}


@router.get("/{slug}/knowledge")
def get_knowledge(slug: str) -> dict:
    it = _open(slug)
    knowledge.apply(it)
    b = building(it)
    k = knowledge.get(it)
    return {"tags": k["tags"], "terms": k["terms"], "notes": k["notes"], "late": _late(it),
            "prompts": _prompts(b), "targets": _targets(b), "topics": list(TOPICS),
            "families": [{"id": f, "name": twin.FAMILY_NAME.get(f, f)} for f in knowledge.FAMILIES],
            "classes": _classes(),
            "units_with_notes": sum(1 for key in knowledge.notes_for(it) if key.startswith("unit:"))}


class Tag(BaseModel):
    prefix: str
    cls: str
    family: str
    terminal: bool = False


class Term(BaseModel):
    phrase: str
    cls: str


class Note(BaseModel):
    target: str
    topic: str
    body: str
    author: str


def _check_class(cls: str, kind: str) -> None:
    if cls not in _classes()[kind]:
        raise HTTPException(422, f"{cls} is not a {kind} class of the knowledge model.")


@router.post("/{slug}/knowledge/tag")
def add_tag(slug: str, t: Tag, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    _check_class(t.cls, "equipment")
    with _lock(slug):
        it = _open(slug)
        try:
            knowledge.add_tag(it, t.prefix, t.cls, t.family, t.terminal, by=user.email or "you")
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
    _saved(it)
    p = t.prefix.strip().upper().rstrip("-")
    asks = _hook(s, user, it, "knowledge_tag", f"{p} is a {t.cls}", t.model_dump(),
                 rule={"area": "tag_prefix", "when": {"prefix": p}, "then": {"class": t.cls, "family": t.family}})
    return get_knowledge(slug) | {"asks": asks}


@router.post("/{slug}/knowledge/term")
def add_term(slug: str, t: Term, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    _check_class(t.cls, "point")
    with _lock(slug):
        it = _open(slug)
        try:
            knowledge.add_term(it, t.phrase, t.cls, by=user.email or "you")
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
    _saved(it)
    asks = _hook(s, user, it, "knowledge_term", f"{t.phrase} is a {t.cls}", t.model_dump(),
                 rule={"area": "point_term", "when": {"phrase": " ".join(t.phrase.split()).lower()},
                       "then": {"class": t.cls}})
    return get_knowledge(slug) | {"asks": asks}


@router.post("/{slug}/knowledge/note")
def add_note(slug: str, n: Note, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    with _lock(slug):
        it = _open(slug)
        targets = _targets(building(it))
        if n.target not in targets:
            raise HTTPException(422, f"Nothing called {n.target} in this building.")
        try:
            knowledge.add_note(it, n.target, targets[n.target], n.topic, n.body, n.author)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
    _saved(it)
    _hook(s, user, it, "knowledge_note", f"Note on {targets[n.target]}: {n.body[:80]}", n.model_dump())
    return get_knowledge(slug)


@router.delete("/{slug}/knowledge/{kind}/{index}")
def remove(slug: str, kind: str, index: int, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    if kind not in ("tags", "terms", "notes"):
        raise HTTPException(404, "kind is tags, terms or notes")
    with _lock(slug):
        it = _open(slug)
        rows = knowledge.get(it)[kind]
        if not 0 <= index < len(rows):
            raise HTTPException(404, f"No {kind} entry {index}")
        gone = rows[index]
        knowledge.remove(it, kind, index)
    _saved(it)
    _hook(s, user, it, "knowledge_remove", f"Removed a {kind[:-1]}", {"kind": kind, "entry": gone})
    return get_knowledge(slug)


@router.get("/{slug}/knowledge.yaml")
def export(slug: str) -> Response:
    it = _open(slug)
    return Response(knowledge.export(it), media_type="application/x-yaml",
                    headers={"Content-Disposition": f'attachment; filename="{it.slug}_knowledge.yaml"'})


@router.post("/{slug}/knowledge/file")
def from_file(slug: str, file: UploadFile = File(...), s: Store = Depends(store),
              user: User = Depends(current_user)) -> dict:
    """A YAML file in the export's shape is added as it is; any other file is read by a model that proposes the rules
    and notes it teaches, each with the words it comes from, for the person to tick. The file is kept with the
    project's documents either way."""
    from .. import file_ai, fileread, library
    it = _open(slug)
    name, data = file.filename or "knowledge", file.file.read()
    library.add(it.slug, name, data)
    classes = {k: set(v) for k, v in _classes().items()}
    if fileread.ext_of(name) in ("yaml", "yml"):
        with _lock(slug):
            it = _open(slug)
            added, problems = knowledge.load(it, data.decode("utf-8", "replace"), classes)
        _saved(it)
        if added:
            _hook(s, user, it, "knowledge_file", f"Added {added} from {name}", {"file": name, "added": added})
        return {"added": added, "problems": problems, "proposals": None}
    content = fileread.read(name, data)
    if not content.readable:
        return {"added": 0, "problems": [content.note or f"Nothing readable in {name}."], "proposals": None}
    try:
        props = file_ai.propose_knowledge(content, name, it.name, sorted(classes["equipment"]),
                                          sorted(classes["point"]), store=s, project=intake_project(it))
    except Exception as e:  # noqa: BLE001 - AI off or every model failed: say so, keep the file
        return {"added": 0, "problems": [f"{name} could not be read by a model: {e}"], "proposals": None}
    return {"added": 0, "problems": [], "proposals": dict(props, file=name)}


class Picked(BaseModel):
    file: str
    items: list[dict]


@router.post("/{slug}/knowledge/proposals")
def add_proposals(slug: str, p: Picked, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    by = f"{p.file} (confirmed by {user.email or 'you'})"
    with _lock(slug):
        it = _open(slug)
        b = building(it)
        units = {e["tag"].upper(): n for n, e in b["equip"].items()}
        try:
            for x in p.items:
                row = x.get("row") or {}
                if x.get("kind") == "tag":
                    knowledge.add_tag(it, row["prefix"].upper(), row["class"], row["family"], row.get("terminal", False), by)
                elif x.get("kind") == "term":
                    knowledge.add_term(it, row["phrase"], row["class"], by)
                elif x.get("kind") == "note":
                    lab = row.get("target_label", "")
                    target = f"unit:{units[lab.upper()]}" if lab.upper() in units else "building"
                    knowledge.add_note(it, target, lab if target != "building" else "the whole building",
                                       row["topic"], row["body"], by)
        except (KeyError, ValueError) as e:
            raise HTTPException(422, f"Could not add: {e}") from e
    _saved(it)
    _hook(s, user, it, "knowledge_file", f"Added {len(p.items)} from {p.file}", {"file": p.file, "items": p.items})
    return get_knowledge(slug)


@router.get("/{slug}/waiting")
def waiting(slug: str) -> dict:
    it = _open(slug)
    proposed = [f for f in it.facts() if f["status"] == "proposed" and not f.get("ask")]
    row = lambda f: {"id": f["id"], "label": f["label"], "kind": f["kind"], "step": f.get("step", ""),  # noqa: E731
                     "conf": f["data"].get("agree_confidence") or f["conf"], "agree": bool(f["data"].get("agree"))}
    agree = sorted((row(f) for f in proposed if f["data"].get("agree")), key=lambda r: -r["conf"])
    single = [row(f) for f in proposed if not f["data"].get("agree")]
    return {"agree": agree, "single": single}


class Ids(BaseModel):
    ids: list[str]


@router.post("/{slug}/waiting/accept")
def accept(slug: str, body: Ids, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    with _lock(slug):
        it = _open(slug)
        waiting_ids = {f["id"] for f in it.facts() if f["status"] == "proposed" and not f.get("ask")}
        ids = [i for i in body.ids if i in waiting_ids]
        for i in ids:
            it.decide(i, "confirmed")
    _saved(it)
    if ids:
        _hook(s, user, it, "confirmed_all", f"Accepted {len(ids)} waiting facts", {"facts": ids[:500]},
              kind="setup_answer")
    return {"confirmed": len(ids)}


@router.get("/{slug}/spotcheck")
def spot(slug: str) -> dict:
    it = _open(slug)
    return spotcheck.report(it) | {"rate": spotcheck.rate(), "cap": spotcheck.cap()}


@router.get("/{slug}/export.json")
def export_json(slug: str) -> Response:
    it = _open(slug)
    g = {"building": it.name, "location": it.location, "facts": it.facts(), "knowledge": knowledge.get(it)}
    return Response(json.dumps(g, indent=1, ensure_ascii=False, default=str), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{it.slug}_knowledge_graph.json"'})
