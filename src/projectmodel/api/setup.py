"""The guided setup: a new building from its documents, one step at a time (intake/ does the work).

    GET    /api/setup                                     buildings in progress, example projects, the steps
    GET    /api/setup/locate?q=&name=                     places for an address, before the building exists (step 0)
    POST   /api/setup                                     {name, address, kind, area, example, reuse, location}: a new
                                                          building. `location`: the place confirmed on step 0's map.
                                                          `example`: its documents go into the steps at once (those
                                                          on hand; the others each step still offers). `reuse`: a
                                                          building in the setup whose documents are copied in
    GET    /api/setup/{slug}                              the building: location, each step's files, counts, staleness
    DELETE /api/setup/{slug}                              remove it (its project, if finished, stays)
    POST   /api/setup/{slug}/reset                        start over: uploads, facts and answers go
    GET    /api/setup/{slug}/locate?q=                    places matching an address or a building name
    POST   /api/setup/{slug}/location                     {location, confirmed_by}: where the building is
    POST   /api/setup/{slug}/steps/{step}/files           upload (multipart, one or more files)
    POST   /api/setup/{slug}/steps/{step}/example         add the example project's document for this step
    DELETE /api/setup/{slug}/steps/{step}/files/{name}    remove a file (the step is read again)
    POST   /api/setup/{slug}/steps/{step}/share           {file}: a file already in another step, used by this one too
    POST   /api/setup/{slug}/files/sort?file=             sort a PDF's pages once (server-sent events: page n of N)
    GET    /api/setup/{slug}/steps/{step}/pages?file=     the step's view of a file's pages: ticked, check, why, and
                                                          the other steps that read or are offered each page
    POST   /api/setup/{slug}/steps/{step}/pages           {file, pages}: the pages a person confirmed for this step
                                                          (0-based); only those are read (intake/page_pick.py)
    POST   /api/setup/{slug}/steps/{step}/read            read the step: the reader's log streams (server-sent events)
    GET    /api/setup/{slug}/facts?step=&status=          what was read, with every decision applied
    GET    /api/setup/{slug}/questions?step=              what waits for a person
    POST   /api/setup/{slug}/facts/{fact_id}/answer       {status: confirmed|rejected|fixed, value, field} or a spot
                                                          check's {given, status}; {status: "undo"} takes it back.
                                                          Returns `asks`: "Save this as a rule?" lines due (D5)
    POST   /api/setup/{slug}/questions/accept-all         confirm what the readers proposed (spot checks stay)
    POST   /api/setup/{slug}/questions/undo               {ids}: take those answers back (the toast's Undo)
    GET    /api/setup/{slug}/score                        the readers against the answer key, when there is one
    POST   /api/setup/{slug}/finish                       publish: the building becomes a project
    POST   /api/setup/{slug}/finish/stream                the same, its stages and model calls as server-sent events

After every change the building's folder is saved to Cloud Storage when a bucket is set (db/blobs.py), so a restart
loses nothing.
"""
from __future__ import annotations

import os
import time
import threading
from collections import Counter

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel

from .. import journal
from ..db.blobs import get_blobs
from ..db.store import Store
from ..intake import examples, page_pick, score as scoring, steps
from ..intake.publish import STAGES, project_id as intake_project, publish
from ..intake.state import Intake, list_intakes
from ..memory_hooks import asks_for
from .auth import User, current_user
from .deps import changed, store
from .stream import sse

router = APIRouter(prefix="/api/setup", tags=["setup"])
DOC_STEPS = [s for s in steps.STEPS if s.types]  # the five documents; the last step (review) reads nothing
_locks: dict[str, threading.Lock] = {}


def _lock(slug: str) -> threading.Lock:
    return _locks.setdefault(slug, threading.Lock())


def _open(slug: str) -> Intake:
    it = Intake(slug)
    if not it.s:
        raise HTTPException(404, f"No building {slug} in the setup")
    return it


def _saved(it: Intake) -> None:
    """The building's folder to the bucket (nothing to do without one)."""
    get_blobs().save_dir(f"intake/{it.slug}")


def _step_json(s) -> dict:
    return {"id": s.id, "n": s.n, "title": s.title, "ask": s.ask, "types": list(s.types), "builds": s.builds,
            "looks_for": s.looks_for, "needs": list(s.needs)}


def _example_json(ex) -> dict:
    return {"slug": ex.slug, "name": ex.name, "place": ex.place, "address": ex.address, "kind": ex.kind,
            "owner": ex.owner, "blurb": ex.blurb, "notes": list(ex.notes), "plans_only": ex.plans_only,
            "docs": {k: {"name": d.name, "what": d.what, "stand_in": d.stand_in} for k, d in ex.docs.items()}}


def _counts(facts: list[dict]) -> dict:
    c = Counter(f["status"] for f in facts)
    return {"facts": len(facts), "confirmed": c["confirmed"], "proposed": c["proposed"], "rejected": c["rejected"],
            "questions": sum(1 for f in facts if f["status"] == "proposed" and f.get("ask")),
            "kinds": dict(Counter(f["kind"] for f in facts))}


def building(it: Intake) -> dict:
    ex = examples.get(it.example)
    out_steps = []
    for s in DOC_STEPS:
        facts = it.facts(s.id)
        d = ex.docs.get(s.id) if ex else None
        out_steps.append({
            **_step_json(s), "files": [_file_json(it, s.id, f) for f in it.files(s.id)], "offers": _offers(it, s.id),
            "done": it.done(s.id), "read_at": it.read_at(s.id) or None, "stale": steps.stale(it, s.id),
            "log": it.log(s.id), **_counts(facts),
            "example": None if not ex else (
                {"name": d.name, "what": d.what, "stand_in": d.stand_in,
                 "ready": examples.available(ex.slug, s.id)} if d else {"missing": examples.missing_note(s.id, ex.slug)})})
    allf = it.facts()
    published = it.s.get("published")
    return {"slug": it.slug, "name": it.name, "address": it.s.get("address", ""), "location": it.location,
            "kind": it.s.get("kind", ""), "area": it.s.get("area", ""), "reused_from": it.s.get("reused_from"),
            "example": _example_json(ex) if ex else None, "test": it.s.get("test", False),
            "created": it.s.get("created"), "updated": it.s.get("updated"), "steps": out_steps,
            "review": {**_counts(allf), "open_questions": len(it.open_questions()),
                       "waiting": sum(1 for f in allf if f["status"] == "proposed" and not f.get("ask")),
                       "answer_key": _answer_key(it)},
            "published": published, "project": published["project"] if published else intake_project(it),
            "knowledge": {k: len(it.s.get("knowledge", {}).get(k, [])) for k in ("tags", "terms", "notes")}}


def _file_json(it: Intake, step: str, f: dict) -> dict:
    """A file of a step, with its pages when sorted and the pages a person picked for this step."""
    rows = it.sorted_already(f["name"])
    pick = it.pick(step, f["name"])
    return {**{k: f[k] for k in ("name", "size", "sha256", "added")}, "shared_from": f.get("shared_from"),
            "pdf": f["name"].lower().endswith(".pdf"), "pages": len(rows) if rows is not None else None,
            "picked": len(pick["pages"]) if pick else None}


def _offers(it: Intake, step: str) -> list[dict]:
    """Files in the building's other steps this step could read pages of: how many look like this step's (None when
    the file is not sorted yet)."""
    if step not in page_pick.STEP_KINDS:
        return []
    mine = {f["sha256"] for f in it.files(step)}
    out, seen = [], set()
    for other, files in it.s["files"].items():
        for f in files:
            if other == step or f["sha256"] in mine or f["sha256"] in seen or not f["name"].lower().endswith(".pdf"):
                continue
            seen.add(f["sha256"])
            rows = it.sorted_already(f["name"])
            n = sum(1 for r in page_pick.suggest(rows, step) if r["suggested"]) if rows is not None else None
            out.append({"file": f["name"], "step": other, "pages": len(rows) if rows is not None else None, "match": n})
    return out


def _answer_key(it: Intake) -> str | None:
    keys = scoring.answer_keys()
    key = (it.example if it.example in keys else None) or next((k for k in keys if k.split("_")[0] in it.slug), None)
    return key if key and key != "liberty_boe" else None  # the held-out set is never scored here (CLAUDE.md §5)


# the list and the building -----------------------------------------------------------------------------------------

@router.get("")
def index() -> dict:
    """The buildings in progress, each with how far it got (so look-alike copies of an example can be told apart and
    the example's card can offer to continue instead of starting another copy: ux-review F4)."""
    doc_ids = [s.id for s in DOC_STEPS]
    buildings = []
    for b in list_intakes():
        read = set(b.pop("read"))
        buildings.append({**b, "steps_read": sum(1 for s in doc_ids if s in read), "steps_total": len(doc_ids)})
    return {"buildings": buildings, "examples": [_example_json(e) for e in examples.EXAMPLES.values()],
            "steps": [_step_json(s) for s in steps.STEPS]}


class NewBuilding(BaseModel):
    name: str
    address: str = ""
    kind: str = ""        # building type: Office, Laboratory...
    area: str = ""        # floor area as typed (ft²)
    example: str | None = None
    reuse: str | None = None
    location: dict | None = None  # a place from a map search, confirmed on step 0's map


def preload_example(it: Intake, slug: str) -> list[str]:
    """Put the example's documents into the steps, those on hand without a download. Returns the steps filled."""
    filled = []
    for s in DOC_STEPS:
        if not examples.doc(slug, s.id) or not examples.available(slug, s.id):
            continue
        try:
            path = examples.file_for(slug, s.id)
        except examples.ExampleError:
            continue
        if path:
            it.add_file(s.id, path.name, path.read_bytes())
            filled.append(s.id)
    return filled


def copy_documents(it: Intake, src: Intake) -> list[str]:
    """Copy another building's uploads, step by step, untouched. Returns the steps filled."""
    filled = []
    for s in DOC_STEPS:
        for f in src.files(s.id):
            p = src.path(f)
            if p.exists():
                it.add_file(s.id, f["name"], p.read_bytes())
                if s.id not in filled:
                    filled.append(s.id)
    return filled


@router.post("")
def create(b: NewBuilding, user: User = Depends(current_user)) -> dict:
    if not b.name.strip():
        raise HTTPException(422, "Give the building a name.")
    if b.example and not examples.get(b.example):
        raise HTTPException(422, f"No example project {b.example}")
    src = None
    if b.reuse:
        src = Intake(b.reuse)
        if not src.s:
            raise HTTPException(422, f"No building {b.reuse} in the setup to take documents from")
    if b.location:
        _check_location(b.location)
    it = Intake.create(b.name.strip(), b.address.strip(), example=b.example)
    if b.location:
        it.set_location(b.location, user.name)
    if b.kind.strip() or b.area.strip():
        it.s.update({"kind": b.kind.strip(), "area": b.area.strip()})
        it.save()
    with _lock(it.slug):
        if b.example:
            preload_example(it, b.example)
        if src:
            copy_documents(it, src)
            it.s["reused_from"] = src.slug
            it.save()
    _saved(it)
    return building(Intake(it.slug))


@router.get("/locate")
def locate_new(q: str, name: str = "") -> dict:
    """Step 0 of a building not created yet: the places for the typed address (declared before /{slug})."""
    return _places(q, name)


@router.get("/{slug}")
def get_building(slug: str) -> dict:
    return building(_open(slug))


@router.delete("/{slug}")
def delete(slug: str, user: User = Depends(current_user)) -> dict:
    it = _open(slug)
    with _lock(slug):
        it.delete()
    get_blobs().save_dir(f"intake/{slug}")  # the folder is gone: so are its files in the bucket
    return {"removed": slug}


@router.post("/{slug}/reset")
def reset(slug: str, user: User = Depends(current_user)) -> dict:
    it = _open(slug)
    with _lock(slug):
        it.reset()
    _saved(it)
    return building(it)


# location ------------------------------------------------------------------------------------------------------------

def _places(q: str, name: str) -> dict:
    from ..locate import LocateError, get_geocoder, location_dict, search_broadening
    g = get_geocoder(os.environ.get("GOOGLE_MAPS_API_KEY") or None)
    try:
        places, used = search_broadening(g, q, name)
        return {"provider": g.name, "places": [location_dict(x) for x in places], "query": used,
                "broader": used != q}
    except LocateError as e:
        raise HTTPException(502, str(e)) from e


def _check_location(loc: dict) -> None:
    if not {"address", "lat", "lng"} <= set(loc):
        raise HTTPException(422, "A location needs an address, lat and lng.")
    if loc.get("provider") not in ("google", "openstreetmap"):
        raise HTTPException(422, "A location comes from a map search (Google or OpenStreetMap).")


@router.get("/{slug}/locate")
def locate(slug: str, q: str) -> dict:
    return _places(q, _open(slug).name)


class Located(BaseModel):
    location: dict
    confirmed_by: str | None = None


@router.post("/{slug}/location")
def set_location(slug: str, b: Located, user: User = Depends(current_user)) -> dict:
    it = _open(slug)
    _check_location(b.location)
    with _lock(slug):
        it.set_location(b.location, b.confirmed_by or user.name)
    _saved(it)
    return building(it)


# files and reading ---------------------------------------------------------------------------------------------------

def _doc_step(step: str):
    s = steps.BY_ID.get(step)
    if not s or not s.types:
        raise HTTPException(404, f"No document step {step}")
    return s


@router.post("/{slug}/steps/{step}/files")
async def upload(slug: str, step: str, files: list[UploadFile] = File(...), user: User = Depends(current_user)) -> dict:
    from .. import fileread
    it, s = _open(slug), _doc_step(step)
    added = []
    for f in files:
        data = await f.read()
        try:
            name, data = fileread.for_step(f.filename or "upload", data, s.types)
        except fileread.NotForThisStep as e:
            raise HTTPException(422, str(e)) from e
        with _lock(slug):
            it = Intake(slug)
            it.add_file(step, name, data)
        added.append(name)
    _saved(it)
    return {"added": added, "building": building(Intake(slug))}


@router.post("/{slug}/steps/{step}/example")
def use_example(slug: str, step: str, user: User = Depends(current_user)) -> dict:
    it, _ = _open(slug), _doc_step(step)
    if not examples.get(it.example):
        raise HTTPException(422, "This building was not started from an example project.")
    try:
        path = examples.file_for(it.example, step)
    except examples.ExampleError as e:
        raise HTTPException(502, str(e)) from e
    if path is None:
        raise HTTPException(404, examples.missing_note(step, it.example))
    with _lock(slug):
        it = Intake(slug)
        it.add_file(step, path.name, path.read_bytes())
    _saved(it)
    return {"added": [path.name], "building": building(it)}


class Share(BaseModel):
    file: str


class Pick(BaseModel):
    file: str
    pages: list[int]


@router.post("/{slug}/steps/{step}/share")
def share(slug: str, step: str, b: Share, user: User = Depends(current_user)) -> dict:
    """Use a file already added to another step (one package, many steps): nothing is copied, nothing read yet."""
    _open(slug)
    _doc_step(step)
    with _lock(slug):
        it = Intake(slug)
        try:
            it.share_file(step, b.file)
        except KeyError as e:
            raise HTTPException(404, f"No file {b.file} in this building") from e
    _saved(it)
    return {"added": [b.file], "building": building(Intake(slug))}


@router.post("/{slug}/files/sort")
def sort_pages(slug: str, file: str, user: User = Depends(current_user)):
    """Sort a PDF's pages once; `progress` events say how far, `done` returns the page count."""
    it = _open(slug)
    path = it.file_by_name(file)
    if path is None or path.suffix.lower() != ".pdf":
        raise HTTPException(404, f"No PDF {file} in this building")

    def work(emit):
        rows = Intake(slug).sorted_already(file)
        if rows is None:
            rows = page_pick.sort_file(path, progress=lambda d, n: emit("progress", {"done": d, "of": n}))
            with _lock(slug):  # the slow part ran outside the lock: keep the sort in the state as it is now
                Intake(slug).keep_sort(file, rows)
            _saved(Intake(slug))
        return {"pages": len(rows)}

    return sse(work)


@router.get("/{slug}/steps/{step}/pages")
def step_pages(slug: str, step: str, file: str) -> dict:
    """The step's view of a sorted file's pages ({sorted: false} before the file is sorted: POST files/sort)."""
    it = _open(slug)
    _doc_step(step)
    f = next((f for f in it.files(step) if f["name"] == file), None)
    if f is None:
        raise HTTPException(404, f"{file} is not in this step")
    rows = it.sorted_already(file)
    if rows is None:  # the browser sorts it (POST files/sort, with progress) and asks again
        return {"file": file, "step": step, "sorted": False}
    own = not f.get("shared_from")
    view = page_pick.suggest(rows, step, own=own)
    # the other steps: the pages they read (a confirmed pick) or are offered (their suggestion, for a file they have)
    picked_in: dict[int, list[str]] = {}
    offered_in: dict[int, list[str]] = {}
    for other in page_pick.PICK_STEPS:
        if other == step:
            continue
        theirs = next((g for g in it.files(other) if g["sha256"] == f["sha256"]), None)
        pick = it.pick(other, theirs["name"]) if theirs else None
        if pick:
            for p in pick["pages"]:
                picked_in.setdefault(p, []).append(other)
            continue
        for r in page_pick.suggest(rows, other, own=bool(theirs and not theirs.get("shared_from"))):
            if r["suggested"] and not r["check"]:
                offered_in.setdefault(r["page"], []).append(other)
    pick = it.pick(step, file)
    keep = ("page", "sheet", "title", "kind", "by", "conf", "note", "suggested", "check", "also")
    return {"file": file, "step": step, "own": own, "n": len(rows), "noun": page_pick.NOUN.get(step, step),
            "pages": [{**{k: r.get(k) for k in keep}, "picked_in": picked_in.get(r["page"], []),
                       "offered_in": offered_in.get(r["page"], [])} for r in view],
            "suggested": [r["page"] for r in view if r["suggested"]],
            "pick": pick, "dedicated": any(r.get("fallback") for r in view)}


@router.post("/{slug}/steps/{step}/pages")
def set_pages(slug: str, step: str, b: Pick, user: User = Depends(current_user)) -> dict:
    """Save the pages a person confirmed for this step (method human, with who and when); the step reads only those."""
    _open(slug)
    _doc_step(step)
    with _lock(slug):
        it = Intake(slug)
        if not any(f["name"] == b.file for f in it.files(step)):
            raise HTTPException(404, f"{b.file} is not in this step")
        rows = it.sorted_already(b.file)
        n = len(rows) if rows is not None else None
        if n is not None and any(not 0 <= p < n for p in b.pages):
            raise HTTPException(422, f"{b.file} has {n} pages")
        f = next(f for f in it.files(step) if f["name"] == b.file)
        sug = [r["page"] for r in page_pick.suggest(rows, step, own=not f.get("shared_from")) if r["suggested"]] \
            if rows is not None else []
        it.set_pick(step, b.file, b.pages, sug, by=(user.name or user.email) if user else "someone")
    _saved(it)
    return building(Intake(slug))


@router.delete("/{slug}/steps/{step}/files/{name}")
def remove_file(slug: str, step: str, name: str, user: User = Depends(current_user)) -> dict:
    _open(slug)
    _doc_step(step)
    with _lock(slug):
        it = Intake(slug)
        it.remove_file(step, name)
        steps.run(it, step, lambda m: None)  # what is left is read again (nothing left: the step is cleared)
    _saved(it)
    return building(Intake(slug))


@router.post("/{slug}/steps/{step}/read")
def read(slug: str, step: str, user: User = Depends(current_user)):
    """Read the step's files; each line of the reader's log is an event, then `done` with the fact count."""
    _open(slug)
    _doc_step(step)

    def work(emit):
        with _lock(slug), _calls_to(emit, slug):
            it = Intake(slug)
            n = steps.run(it, step, lambda line: emit("log", {"line": line}), stage=lambda **e: emit("stage", e))
        _saved(it)
        return {"facts": n, "building": building(Intake(slug))}

    return sse(work)


def _calls_to(emit, slug: str):
    """Every model call made for this building while the work runs, as a `call` event: the job, the model, its cost
    and time (the same numbers as the llm_calls log)."""
    from ..ai.calls import watch

    def heard(c: dict) -> None:
        if str(c.get("project", "")).startswith(f"intake:{slug}"):
            emit("call", {k: c.get(k) for k in ("job", "model", "cost_usd", "latency_s", "ok", "error")})
    return watch(heard)


# facts and answers ---------------------------------------------------------------------------------------------------

def _fact_json(f: dict) -> dict:
    return {k: f.get(k) for k in ("id", "kind", "label", "data", "src", "method", "conf", "step", "ask", "status",
                                   "decided", "rules")}  # rules: "used rule X" (D5)


@router.get("/{slug}/facts")
def facts(slug: str, step: str | None = None, status: str | None = None, kind: str | None = None) -> dict:
    it = _open(slug)
    fs = [f for f in it.facts(step, kind) if not status or f["status"] == status]
    return {**_counts(fs), "count": len(fs), "facts": [_fact_json(f) for f in fs]}  # the list wins over the count


@router.get("/{slug}/questions")
def questions(slug: str, step: str | None = None) -> dict:
    it = _open(slug)
    qs = it.open_questions(step)
    answered = [f for f in it.facts(step) if f.get("ask") and (f["method"] == "human" or f.get("decided"))]
    return {"questions": [_fact_json(f) for f in qs], "answered": [_fact_json(f) for f in answered]}


class Answer(BaseModel):
    status: str  # confirmed | rejected | fixed | undo
    value: object | None = None
    field: str | None = None
    given: object | None = None  # a spot check's answer
    skipped: bool = False         # a spot check the person cannot tell


@router.post("/{slug}/facts/{fact_id:path}/answer")
def answer(slug: str, fact_id: str, a: Answer, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    it = _open(slug)
    f = it.fact(fact_id)
    if f is None:
        raise HTTPException(404, f"No fact {fact_id}")
    spot = bool((f.get("ask") or {}).get("spot"))
    result = None
    with _lock(slug):
        it = Intake(slug).attach(s, user.email)  # each answer in the person's journal, once they agreed (D5)
        if a.status == "undo":
            it.undo(fact_id)
        elif spot and a.skipped:
            it.decide(fact_id, "confirmed", spot={"skipped": True})
        elif spot:
            if a.status not in ("fixed", "rejected"):
                raise HTTPException(422, "A spot check takes your answer (given) or a rejection.")
            result = it.answer_spot(fact_id, a.given, a.status)
        elif a.status in ("confirmed", "rejected"):
            it.decide(fact_id, a.status)
        elif a.status == "fixed":
            it.decide(fact_id, "fixed", a.value, a.field)
        else:
            raise HTTPException(422, f"Unknown answer {a.status}")
    _saved(it)
    return {"fact": _fact_json(Intake(slug).fact(fact_id)), "spot_right": result,
            "asks": asks_for(s, it.project, user.email)}


@router.post("/{slug}/questions/accept-all")
def accept_all(slug: str, step: str | None = None, s: Store = Depends(store),
               user: User = Depends(current_user)) -> dict:
    with _lock(slug):
        it = _open(slug)
        qs = [f for f in it.open_questions(step) if not f["ask"].get("spot")]
        for f in qs:
            it.decide(f["id"], "confirmed")
    if qs:  # one episode for the bulk answer, not one per fact
        journal.record(s, "setup_answer", user.email, f"Confirmed {len(qs)} answers in bulk"
                       + (f" ({step})" if step else ""), {"facts": [f["id"] for f in qs][:500], "step": step},
                       project=it.project, action="confirmed_all")
    _saved(it)
    return {"confirmed": len(qs), "ids": [f["id"] for f in qs]}  # ids: what the toast's Undo takes back (F8)


class Ids(BaseModel):
    ids: list[str]


@router.post("/{slug}/questions/undo")
def undo_answers(slug: str, b: Ids, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    """Take back answers given together (Accept every suggestion's Undo, ux-review F8): each question is open again."""
    with _lock(slug):
        it = Intake(slug).attach(s, user.email)
        if not it.s:
            raise HTTPException(404, f"No building {slug} in the setup")
        done = [i for i in b.ids if it.fact(i) is not None]
        for i in done:
            it.undo(i)
    _saved(it)
    return {"undone": len(done)}


@router.get("/{slug}/score")
def score(slug: str) -> dict:
    it = _open(slug)
    key = _answer_key(it)
    if not key:
        return {"answer_key": None, "rows": []}
    return {"answer_key": key, "rows": scoring.score(it, key)}


# What Finish does after the graph is written: real work on the new graph, which also makes the project's first
# pages open at once. Each is a stage the browser shows as it runs (the finish animation, round 2 item 4).
AFTER = (("Binding points to the graphics", "each unit's points on its template's anchors"),
         ("Building the graphics", "the water side, the air side and each floor, drawn from the graph"),
         ("Setting up the 3D render", "the digital twin's levels, rooms and units, and each unit's 3D model"),
         ("Preparing the agent", "its view of the new graph, so it answers about this building at once"),
         # Finish ends with what the project ships, not a to-do list (ux-review F6)
         ("Building the point schedule", "every point each unit needs, from the documents read"),
         ("Building the deliverables", "every file to ship, in the contractor's format"))
FINISH_STAGES = (*STAGES, *(t for t, _ in AFTER))


def _after_publish(request: Request, s: Store, project: str, stage=None) -> None:
    from ..graphics.floor import render_floor
    from ..graphics.system import render_air, render_water
    from ..intake.steps import Stages
    from ..projects import site_of
    from ..twin_view import twin_payload
    from .deps import graph_tools
    from .graph import equipment_models
    from .graphics import _coverage
    stages = Stages(stage, prefix="after")  # publish's own stages are s1, s2, s3
    (bind, bind_d), (draw, draw_d), (three, three_d), (agent, agent_d), (sched, sched_d), (deliver, deliver_d) = AFTER
    with stages(bind, detail=bind_d) as said:
        rows = _coverage(request, s, project)[1]
        said["detail"] = (f"{sum(r.bound for r in rows):,} of {sum(r.points for r in rows):,} points on "
                          f"{len(rows):,} units bound")
    with stages(draw, detail=draw_d) as said:
        twin = twin_payload(s, project, site_of(project).name)
        made = [render_water(twin), render_air(twin)]
        if twin.get("source") == "graph":
            made += [render_floor(twin, lv["id"]) for lv in twin["levels"]]
        said["detail"] = f"{len(made)} drawings, {sum(len(g.placed) for g in made):,} units placed"
    with stages(three, detail=three_d) as said:
        models = equipment_models(s, project)
        said["detail"] = (f"{len(twin.get('levels') or [])} levels, {len(twin['equip']):,} units in the twin, "
                          f"{len(models['equipment']):,} with a 3D model")
    with stages(agent, detail=agent_d):
        graph_tools(request, s, project)
    # an estimate asks the models what the rules leave: the stage says so, with the model it tries first
    with stages(sched, job="point_schedule" if _schedule_mode(project) == "estimate" else None, detail=sched_d) as said:
        said["detail"] = _schedule(s, project)
    with stages(deliver, detail=deliver_d) as said:
        from ..outputs import state as ost
        from .deps import knowledge_model

        t0 = time.perf_counter()

        def say(n, of, o, state, error):
            if state == "building":  # n is the one starting now: n - 1 are built
                spent = time.perf_counter() - t0
                said["progress"](f"{n} of {of}: {o.title}", done=n - 1, of=of,
                                 left=round(spent / (n - 1) * (of - n + 1)) if n > 1 else None)
        with request.app.state.lock:
            done = ost.rebuild_stale(s, project, knowledge_model(), by="guided setup", include_unbuilt=True,
                                     progress=say)
        said["detail"] = (f"{len(done['built'])} built" + (f", {len(done['failed'])} could not be built"
                                                            if done["failed"] else ""))


def _schedule_mode(project: str) -> str:
    """As built when the submittal or the BMS export was read, else an estimate (which asks the point_schedule job)."""
    from ..intake.state import Intake
    it = Intake(project.split("/")[0])
    return "as_built" if it.s and (it.done("submittal") or it.done("bms")) else "estimate"


def _schedule(s: Store, project: str) -> str:
    """The project's point schedule, as the Point schedule page would build it: as built when the submittal or the
    BMS export was read (rules only, a couple of seconds), else an estimate from the plans, schedules and sequences
    (the models vote on what the rules leave). A schedule that can't be built leaves Finish done, and says why."""
    from ..iolist import project as io
    mode = _schedule_mode(project)
    try:
        doc = io.build(project, mode=mode, use_ai=mode == "estimate", store=s)
    except io.IOListError as e:
        return f"not built: {e}"
    rows = len(doc.get("rows", []))
    return f"{rows:,} points, {'as built' if mode == 'as_built' else 'an estimate'}"


def _publish(slug: str, s: Store, user: User, stage=None, request: Request | None = None) -> dict:
    with _lock(slug):
        it = Intake(slug)
        project = publish(it, s, stage=stage)
        if request is not None:
            changed(request)
            _after_publish(request, s, project, stage)
    journal.record(s, "setup_published", user.email, f"Published {it.name} as {project}", {"slug": slug},
                   project=project, action="published")
    _saved(it)
    return {"project": project, "building": building(it)}


def _ready_to_finish(slug: str) -> None:
    it = _open(slug)
    if not any(it.done(x.id) for x in DOC_STEPS):
        raise HTTPException(422, "Read at least one document first.")


@router.post("/{slug}/finish")
def finish(slug: str, request: Request, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    _ready_to_finish(slug)
    out = _publish(slug, s, user, request=request)
    changed(request)
    return out


@router.post("/{slug}/finish/stream")
def finish_stream(slug: str, request: Request, s: Store = Depends(store), user: User = Depends(current_user)):
    """Finish, with each stage and model call as an event (the React app shows them as they run), then `done` with
    {project, building}. First a `plan` event names every stage, so the browser can list them before they run.
    Finishing a building that was published before writes a new revision of the same project (publish.py)."""
    _ready_to_finish(slug)

    def work(emit):
        emit("plan", {"stages": list(FINISH_STAGES)})  # every stage, before the first starts (the finish animation)
        with _calls_to(emit, slug):
            out = _publish(slug, s, user, stage=lambda **e: emit("stage", e), request=request)
        changed(request)
        return out

    return sse(work)
