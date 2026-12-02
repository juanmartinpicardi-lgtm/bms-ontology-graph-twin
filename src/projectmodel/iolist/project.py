"""One project's point schedule and I/O plan: built, stored, edited by people, journaled.

The document (data/iolist/<project>.json, through db/blobs so it reaches the bucket on GCP) holds the rows, the
units, the plan and every edit a person made. A rebuild (new documents, a new rule) replays the edits on the new
rows, so a person's work is never lost; an edit whose row is gone is kept and reported.

Every edit is a fact change with method `human`, the row's revision + 1 and its history, journaled (kind `io_plan`)
for people who agreed to be recorded (D5's memory_hooks.action). A pattern-like edit carries its rule (iolist/rules.py
edit_rule): the second time the same rule is seen, the curator proposes it and the edit's answer carries the quiet
"Save this as a rule?" ask.

    doc = build("troop_d/documents")                  # estimate mode, rules + the models' vote
    doc = edit("troop_d/documents", "AHU1:sf-s:1", "io", "NET", person="Ana", store=store, km=km)
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .kb import default_kb
from .score import BANDS, band_of

ROOT = Path(__file__).resolve().parents[3]
TEST_PACKAGES = {"troop_d": ROOT / "test_packages/troop_d"}
ANSWERS = ROOT / "reports/iolist"
EVAL_REPORT = ROOT / "reports/eval/point_schedule.json"
MODES = ("estimate", "as_built")
EDITABLE = ("name", "label", "brick_class", "io", "units", "unit", "controller", "terminal", "note")
ESTIMATE_STEPS = ("plans", "schedules", "sequences")
AS_BUILT_STEPS = (*ESTIMATE_STEPS, "submittal", "bms")


class IOListError(ValueError):
    pass


def site_of(project: str) -> str:
    return project.split("/")[0]


def slug(project: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", project.lower()).strip("-")


def _intake(project: str):
    from ..intake.state import INTAKE_DIR, Intake
    s = site_of(project)
    return Intake(s) if (INTAKE_DIR / s / "state.json").exists() else None


def key_site(project: str) -> str | None:
    """The dev answer key that scores this project, if any: Troop D, or a building set up from its example."""
    s = site_of(project)
    if s in TEST_PACKAGES:
        return s
    it = _intake(project)
    ex = it.example if it else None
    return ex if ex in TEST_PACKAGES else None


def reads_documents(project: str) -> bool:
    """Has this project documents to read a point schedule from: a guided setup, or a test package."""
    return _intake(project) is not None or site_of(project) in TEST_PACKAGES


def inputs_for(project: str, mode: str = "estimate"):
    from .inputs import from_intake, from_package
    it = _intake(project)
    if it is not None:
        return from_intake(it)
    s = site_of(project)
    if s in TEST_PACKAGES:
        return from_package(TEST_PACKAGES[s], AS_BUILT_STEPS if mode == "as_built" else ESTIMATE_STEPS)
    raise IOListError(f"{project}: no guided setup and no test package to read documents from")


class _Offline:
    """A router that never calls: answers come from the saved ones only."""
    ready = False

    def why_not_ready(self) -> str:
        return "offline: saved model answers only"


def saved_answers(site: str) -> dict:
    f = ANSWERS / f"{site}_model_answers.json"
    return json.loads(f.read_text()) if f.exists() else {}


def saved_answers_fill(site: str):
    from .ai import fill
    return fill(project=site, cache=saved_answers(site), router=_Offline())


# storage -------------------------------------------------------------------------------------------------------------

def _doc_key(project: str) -> str:
    return f"iolist/{slug(project)}.json"


def _answers_key(project: str) -> str:
    return f"iolist/{slug(project)}.answers.json"


def load(project: str) -> dict | None:
    from ..db.blobs import get_blobs
    b = get_blobs().get(_doc_key(project))
    return json.loads(b) if b else None


def save(doc: dict) -> None:
    from ..db.blobs import get_blobs
    get_blobs().put(_doc_key(doc["project"]), json.dumps(doc, ensure_ascii=False, default=str).encode(),
                    "application/json")


def contractor_of(project: str) -> str:
    doc = load(project)
    if doc and doc.get("contractor"):
        return doc["contractor"]
    kb = default_kb()
    return kb.profile_set(doc["profile"] if doc else None).get("contractor", "") if doc else ""


# build ---------------------------------------------------------------------------------------------------------------

def build(project: str, *, mode: str = "estimate", profile: str | None = None, use_ai: bool = True, router=None,
          store=None, log=lambda m: None, inputs=None) -> dict:
    """Read the project's documents, make the rows (estimate: rules then the models' vote; as built: the submittal),
    apply the saved edit rules, replay the people's edits, plan the controllers and store the document."""
    from ..db.blobs import get_blobs
    from . import plan as planner
    from . import rules as edit_rules
    from .ai import fill
    from .asbuilt import as_built
    from .estimate import estimate
    if mode not in MODES:
        raise IOListError(f"mode must be one of {', '.join(MODES)}")
    old = load(project) or {}
    kb = default_kb()
    inp = inputs or inputs_for(project, mode)
    ks = key_site(project)
    cache = saved_answers(ks) if ks else {}
    raw = get_blobs().get(_answers_key(project))
    cache |= json.loads(raw) if raw else {}
    ai_summary = None
    if mode == "estimate":
        f = fill(project=project, cache=cache, router=router if use_ai else _Offline(), store=store,
                 kb=kb, log=log)
        est = estimate(inp, kb=kb, ai=f, log=log)
        ai_summary = f.summary
        get_blobs().put(_answers_key(project), json.dumps(cache).encode(), "application/json")
    else:
        est = as_built(inp)
    pid = profile or old.get("profile") or planner.pick_profile(kb, inp.docs_text)
    contractor = old.get("contractor") or kb.profile_set(pid).get("contractor", "")
    saved = edit_rules.load_rules(project, contractor)
    rows = edit_rules.apply_rules(est["rows"], saved, inp.units) if saved else est["rows"]
    doc = {"project": project, "mode": mode, "profile": pid, "contractor": contractor, "rows": rows,
           "units": est["units"], "notes": est["notes"], "submittal_devices": est.get("submittal_devices", []),
           "docs_text": inp.docs_text[:200000], "source": inp.source, "key_site": ks,
           "rules_applied": [{"id": r.get("id"), "scope": r["scope"], "says": edit_rules.describe(r)} for r in saved],
           "model": ai_summary, "built_at": time.time(), "revision": int(old.get("revision") or 0) + 1,
           "edits": list(old.get("edits") or []) if old.get("mode", mode) == mode else [], "lost_edits": []}
    for e in doc["edits"]:
        if not _apply(doc, e):
            doc["lost_edits"].append(e)
    _replan(doc)
    save(doc)
    log(f"Point schedule: {sum(r['status'] not in ('suggested', 'rejected') for r in rows)} points, "
        f"{doc['plan']['summary']['network_devices']} network devices.")
    return doc


def _replan(doc: dict) -> None:
    from .plan import assign
    doc["plan"] = assign(doc["rows"], doc["units"], profile=doc["profile"], docs_text=doc.get("docs_text", ""),
                         conventions=doc.get("conventions"))


def get(project: str, *, build_if_missing: bool = True, **kw) -> dict:
    doc = load(project)
    if doc is None and build_if_missing:
        doc = build(project, **kw)
    if doc is None:
        raise IOListError(f"{project}: no point schedule yet")
    return doc


# edits ---------------------------------------------------------------------------------------------------------------

def _row(doc: dict, rid: str) -> dict | None:
    return next((r for r in doc["rows"] if r["id"] == rid), None)


def _touch(r: dict, by: str, what: dict) -> None:
    r["revision"] = int(r.get("revision") or 0) + 1
    r.setdefault("history", []).append({**what, "by": by, "at": time.time()})


def _apply(doc: dict, e: dict) -> bool:
    """Apply one stored edit to the document's rows. False when its row is gone."""
    by, op = e["by"], e["op"]
    if op == "edit":
        r = _row(doc, e["id"])
        if r is None:
            return False
        _touch(r, by, {"field": e["field"], "old": r.get(e["field"]), "new": e["value"]})
        r[e["field"]] = e["value"]
        r["method"], r["confidence"], r["status"], r["confirmed_by"] = "human", 1.0, "confirmed", by
        return True
    if op in ("accept", "reject", "delete"):
        hit = False
        for rid in e["ids"]:
            r = _row(doc, rid)
            if r is None:
                continue
            hit = True
            _touch(r, by, {"field": "status", "old": r["status"], "new": "confirmed" if op == "accept" else "rejected"})
            if op == "accept":
                r["status"], r["confirmed_by"] = "confirmed", by
            else:
                r["status"], r["method"], r["rejected_by"] = "rejected", "human", by
        return hit
    if op == "add":
        if _row(doc, e["row"]["id"]):
            return True
        doc["rows"].append(dict(e["row"]))
        return True
    if op == "profile":
        doc["profile"] = e["value"]
        return True
    if op == "contractor":
        doc["contractor"] = e["value"]
        return True
    if op == "conventions":
        doc["conventions"] = {**(doc.get("conventions") or {}), **e["value"]}
        return True
    return False


def _commit(doc: dict, e: dict, *, store=None, km=None, summary: str, rule: dict | None = None) -> dict:
    """Store the edit, re-plan, save; then the D5 hook (memory_hooks.action) journals it and asks the curator.
    Returns {doc, asks, episode}: `asks` is the "Save this as a rule?" line when the same edit was made twice."""
    e = {**e, "at": time.time()}
    if not _apply(doc, e):
        raise IOListError("no such row")
    doc["edits"].append(e)
    doc["revision"] = int(doc.get("revision") or 0) + 1
    _replan(doc)
    save(doc)
    if store is None:
        return {"doc": doc, "asks": [], "episode": None}
    from .. import memory_hooks
    res = memory_hooks.action(store, "io_plan", e["by"], summary, project=doc["project"], action=e["op"],
                              detail={k: v for k, v in e.items() if k not in ("by", "at")}, rule=rule, km=km)
    return {"doc": doc, "asks": res["asks"], "episode": res["episode"]}


def _person(person: str | None) -> str:
    if not person or not person.strip():
        raise IOListError("an edit needs the person's name")
    return person.strip()


def edit(project: str, rid: str, field: str, value, *, person: str, store=None, km=None) -> dict:
    from .rules import edit_rule
    from .kb import IO_TYPES
    by = _person(person)
    if field not in EDITABLE:
        raise IOListError(f"{field} cannot be edited here (one of {', '.join(EDITABLE)})")
    if field == "io" and value not in IO_TYPES:
        raise IOListError(f"io must be one of {', '.join(IO_TYPES)}")
    if field == "brick_class" and km is not None and value not in km.classes:
        raise IOListError(f"{value} is not a class of the knowledge model")
    doc = get(project, build_if_missing=False)
    r = _row(doc, rid)
    if r is None:
        raise IOListError(f"no row {rid}")
    rule = edit_rule("edit", r, field, value)
    return _commit(doc, {"op": "edit", "id": rid, "field": field, "value": value, "by": by}, store=store, km=km,
                   summary=f"Point schedule {project}: {r['unit']} {r['label']}: {field} {r.get(field)!r} → {value!r}",
                   rule=rule)


def accept(project: str, *, ids: list[str] | None = None, band: str | None = None, person: str, store=None,
           km=None) -> dict:
    """Confirm rows: the ones named, or every proposed row of a confidence band (bulk accept)."""
    by = _person(person)
    doc = get(project, build_if_missing=False)
    if band is not None:
        if band not in {b[2] for b in BANDS}:
            raise IOListError(f"no band {band!r}")
        ids = [r["id"] for r in doc["rows"] if r["status"] == "proposed" and band_of(r["confidence"]) == band]
    ids = [i for i in ids or [] if _row(doc, i)]
    if not ids:
        return {"doc": doc, "asks": [], "episode": None, "changed": 0}
    out = _commit(doc, {"op": "accept", "ids": ids, "band": band, "by": by}, store=store, km=km,
                  summary=f"Point schedule {project}: accepted {len(ids)} rows" + (f" ({band})" if band else ""))
    return out | {"changed": len(ids)}


def delete(project: str, ids: list[str], *, person: str, store=None, km=None) -> dict:
    from .rules import edit_rule
    by = _person(person)
    doc = get(project, build_if_missing=False)
    rows = [r for i in ids if (r := _row(doc, i))]
    if not rows:
        raise IOListError("no such row")
    rule = edit_rule("delete", rows[0]) if len({(r["family"], r["brick_class"]) for r in rows}) == 1 else None
    return _commit(doc, {"op": "delete", "ids": [r["id"] for r in rows], "by": by}, store=store, km=km,
                   summary=f"Point schedule {project}: deleted {len(rows)} rows ({rows[0]['unit']} {rows[0]['label']}"
                           + (" …)" if len(rows) > 1 else ")"), rule=rule)


def add(project: str, unit: str, fields: dict, *, person: str, store=None, km=None) -> dict:
    from .estimate import make_row
    from .inputs import Unit
    from .rules import edit_rule
    by = _person(person)
    doc = get(project, build_if_missing=False)
    u = next((x for x in doc["units"] if x["tag"] == unit), None)
    if u is None:
        raise IOListError(f"no unit {unit}")
    cls = fields.get("brick_class") or "Point"
    if km is not None and cls not in km.classes:
        raise IOListError(f"{cls} is not a class of the knowledge model")
    io = fields.get("io") or "AV"
    n = 1 + sum(r["unit"] == unit and r["key"] == f"h-{cls.lower()}" for r in doc["rows"])
    row = make_row(Unit(u["tag"], u["family"], u["class"]), key=f"h-{cls.lower()}", name=fields.get("name") or cls,
                   label=fields.get("label") or cls.replace("_", " "), brick_class=cls, io=io,
                   units=fields.get("units", ""), source="human",
                   evidence=[{"source": "human", "ref": by, "text": fields.get("why") or "added by a person"}],
                   method="human", confidence=1.0, n=n, reason=fields.get("why") or "")
    row["status"], row["confirmed_by"] = "confirmed", by
    row["history"] = [{"field": "row", "old": None, "new": "added", "by": by, "at": time.time()}]
    return _commit(doc, {"op": "add", "row": row, "by": by}, store=store, km=km,
                   summary=f"Point schedule {project}: added {cls} ({io}) to {unit}", rule=edit_rule("add", row))


def set_profile(project: str, profile: str, *, person: str, store=None, km=None) -> dict:
    """Switch the controller profile set: the plan is redone and the count before and after returned."""
    kb = default_kb()
    if profile not in kb.profile_ids:
        raise IOListError(f"no profile set {profile!r} (one of {', '.join(kb.profile_ids)})")
    by = _person(person)
    doc = get(project, build_if_missing=False)
    before = doc["plan"]["summary"]
    out = _commit(doc, {"op": "profile", "value": profile, "by": by}, store=store, km=km,
                  summary=f"Point schedule {project}: controller profile {doc['profile']} → {profile}")
    after = out["doc"]["plan"]["summary"]
    return out | {"before": _count(before), "after": _count(after)}


def set_contractor(project: str, contractor: str, *, person: str, store=None, km=None) -> dict:
    by = _person(person)
    doc = get(project, build_if_missing=False)
    return _commit(doc, {"op": "contractor", "value": contractor.strip(), "by": by}, store=store, km=km,
                   summary=f"Point schedule {project}: contractor {contractor.strip()}")


def _count(s: dict) -> dict:
    return {"network_devices": s["network_devices"], "modules": s["modules"], "controllers": s["controllers"],
            "gateways": s["gateways"], "profile": s["profile"]}


# analytics -----------------------------------------------------------------------------------------------------------

def measured_bands() -> dict:
    """Each band's accuracy measured on the dev set (scripts/eval.py point_schedule writes it)."""
    if EVAL_REPORT.exists():
        r = json.loads(EVAL_REPORT.read_text())
        return {"set": r.get("set", "troop_d"), "bands": (r.get("estimate") or {}).get("bands") or {}}
    return {"set": None, "bands": {}}


def analytics(doc: dict) -> dict:
    """Rows by source and by confidence band, how many a person confirmed, and each band's measured accuracy (on the
    dev set; and on this project too when it has an answer key)."""
    from collections import Counter
    live = [r for r in doc["rows"] if r["status"] not in ("suggested", "rejected")]
    people = {r["id"] for r in live if r["status"] == "confirmed" and r.get("confirmed_by") and
              not str(r["confirmed_by"]).startswith(("rule", "submittal reader"))}
    dev = measured_bands()
    here = None
    if doc.get("key_site"):
        from .score import load_key, score
        s = score(doc["rows"], load_key(doc["key_site"]), doc.get("plan"))
        here = {"set": doc["key_site"], "bands": s["bands"], "points": s["points"], "per_unit_type": s["per_unit_type"],
                "controllers": s.get("controllers"), "suggestions": s["suggestions"]}
    bands = []
    for lo, hi, label in BANDS:
        b = [r for r in live if lo <= r["confidence"] < hi]
        bands.append({"band": label, "rows": len(b), "proposed": sum(r["status"] == "proposed" for r in b),
                      "confirmed_by_person": sum(r["id"] in people for r in b),
                      "measured_pct": (dev["bands"].get(label) or {}).get("accuracy_pct"),
                      "here_pct": ((here or {}).get("bands", {}).get(label) or {}).get("accuracy_pct")})
    return {"rows": len(live), "suggested": sum(r["status"] == "suggested" for r in doc["rows"]),
            "rejected": sum(r["status"] == "rejected" for r in doc["rows"]),
            "by_source": dict(Counter(r["source"] for r in live).most_common()),
            "by_method": dict(Counter(r["method"] for r in live).most_common()),
            "bands": bands, "confirmed_by_person": len(people),
            "unconfirmed": sum(r["status"] != "confirmed" for r in live),
            "measured_on": dev["set"], "score": here}
