"""Which make and model a unit is: the order of evidence of plan §6.1, strongest first, and the library entry it
points to.

    1 schedule    the equipment schedule's manufacturer and model columns, or its basis-of-design notes
    2 spec        the specification's basis of design and its acceptable manufacturers (Division 23)
    3 submittal   the controls or mechanical submittal: data sheets and device models
    4 bms         the BMS export: the BACnet device's vendor id and model name
    5 nameplate   a nameplate photo read by a vision model (later, on site)
    6 none        a representative model, with the specification's acceptable manufacturers as candidates

The first rung that names a manufacturer or a model decides; the rungs below it only add candidates and agreement.
A make and model the library has an entry for gives that entry (its model card). A make and model it has no entry
for is kept as is and marked `needs_seek`: the library_seek job files a proposed entry for it. With no make and no
model the unit gets the family's representative entry: good for controls diagrams and estimates, not for field
wiring (the I/O plan says so).

Every choice is a fact like any other (`as_fact`): source, method, confidence, status. Functions take plain values
and return dicts, ready for an API.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .catalog import Library

RANKS = {"schedule": 1, "spec": 2, "submittal": 3, "bms": 4, "nameplate": 5, "none": 6}
CONF = {  # how sure the choice is, per rung and what it names
    ("schedule", "make_model"): 0.95, ("schedule", "make"): 0.85, ("schedule", "model"): 0.8,
    ("spec", "make"): 0.7, ("submittal", "make_model"): 0.92, ("submittal", "make"): 0.85,
    ("submittal", "model"): 0.85, ("bms", "make_model"): 0.88, ("bms", "make"): 0.8, ("bms", "model"): 0.75,
    ("nameplate", "make_model"): 0.9, ("none", "representative"): 0.6,
}


@dataclass
class Evidence:
    kind: str                      # schedule | spec | submittal | bms | nameplate
    manufacturer: str | None = None
    model: str | None = None
    candidates: list[str] = field(default_factory=list)   # acceptable manufacturers this source lists
    basis_of_design: list[str] = field(default_factory=list)
    src: dict = field(default_factory=dict)               # file, page, sheet, row...
    method: str = "parsed"                                # parsed | rule | llm | human
    note: str = ""

    @property
    def rank(self) -> int:
        return RANKS[self.kind]


@dataclass
class Choice:
    unit: str                      # the unit's tag as written
    family: str | None
    manufacturer: str | None
    model: str | None
    entry: str | None              # library entry id (a model card, or the representative)
    representative: bool
    needs_seek: bool               # a make and model with no library entry yet
    entry_status: str | None       # proposed | approved, of the entry
    evidence: str                  # the rung that decided
    rank: int
    candidates: list[str]
    confidence: float
    method: str
    src: dict
    status: str = "proposed"       # proposed | confirmed | rejected
    why: str = ""
    field_wiring: bool = False     # true only with an approved model entry that has a point list
    agree: list[str] = field(default_factory=list)  # other rungs that say the same
    pending: str | None = None     # a proposed entry for this make (model to confirm), while the representative serves

    def as_dict(self) -> dict:
        return asdict(self)


def resolve(unit: str, family: str | None, evidence: list[Evidence], lib: Library) -> Choice:
    """The make and model for one unit from its evidence (any order), and the library entry it points to."""
    ev = sorted(evidence, key=lambda e: e.rank)
    candidates: list[str] = []
    for e in ev:
        for c in [*e.basis_of_design, *e.candidates]:
            name = (lib.manufacturer(c).name if lib.manufacturer(c) else c)
            if name not in candidates:
                candidates.append(name)
    decide = next((e for e in ev if e.manufacturer or e.model), None)
    if decide is None and (spec_bod := next((e for e in ev if e.kind == "spec" and len(e.basis_of_design) == 1), None)):
        decide = Evidence("spec", spec_bod.basis_of_design[0], None, src=spec_bod.src, method="rule",
                          note="the specification's only basis of design")
    if decide is None:
        rep = lib.representative(family)
        if not candidates:
            candidates = lib.candidates(family)
            why_c = "the library's manufacturers for this family (no document lists any)"
        else:
            why_c = "the documents' acceptable manufacturers"
        return Choice(unit, family, None, None, rep.id if rep else None, True, False, rep.status if rep else None,
                      "none", RANKS["none"], candidates, CONF[("none", "representative")], "rule",
                      next((e.src for e in ev if e.src), {}),
                      why=f"No make or model in the documents: representative {family or 'unit'}"
                          f"{_unconfirmed(rep)}; candidates from {why_c}.")
    man = lib.manufacturer(decide.manufacturer)
    make = man.name if man else decide.manufacturer
    model = decide.model
    entry = lib.find(make, model) if model else None
    if entry is None and model and not make:  # a model with no make: any entry whose codes match
        entry = next((e for e in lib.entries.values() if e.kind == "model" and e.matches(model)), None)
        make = entry.manufacturer if entry else None
    what = "make_model" if make and model else "make" if make else "model"
    conf = CONF.get((decide.kind, what), 0.7)
    agree = [e.kind for e in ev if e is not decide and _same(lib, e, make, model)]
    if agree:
        conf = min(0.99, conf + 0.02 * len(agree))
    rep = None if entry else lib.representative(family)
    pending = lib.make_only(make, family) if make and not entry else None
    needs_seek = bool(make and model and (entry is None or not entry.has_point_list))
    src = decide.src
    why = f"{decide.kind.title()} says {make or '?'} {model or ''}".strip()
    if entry:
        why += f": library entry {entry.id} ({entry.status})"
        if needs_seek:
            why += ", no point list yet: library_seek can read one"
    elif needs_seek:
        why += ": no library entry yet, library_seek can propose one"
    else:
        why += f": no model given, representative {family or 'unit'}{_unconfirmed(rep)} until one is"
    return Choice(unit, family, make, model, entry.id if entry else (rep.id if rep else None), entry is None,
                  needs_seek, (entry or rep).status if (entry or rep) else None, decide.kind, decide.rank,
                  candidates, round(conf, 3), decide.method, src, why=why,
                  field_wiring=bool(entry and entry.approved and entry.has_point_list), agree=agree,
                  pending=pending.id if pending else None)


def _unconfirmed(rep) -> str:
    """A stand-in still waiting for a person is usable, but says so."""
    return "" if rep is None or rep.approved else " (unconfirmed: no person has approved this stand-in yet)"


def _same(lib: Library, e: Evidence, make: str | None, model: str | None) -> bool:
    m = lib.manufacturer(e.manufacturer)
    if e.manufacturer and make and (m.name if m else e.manufacturer) == make:
        return not (e.model and model) or e.model.replace("-", "").upper() == model.replace("-", "").upper()
    return bool(make) and make in [lib.manufacturer(c).name if lib.manufacturer(c) else c
                                   for c in e.candidates + e.basis_of_design] and not e.manufacturer


def as_fact(c: Choice, step: str = "library") -> dict:
    """The choice as a fact in the guided setup's shape, with its status: what the graph and the review list keep."""
    if c.representative and not c.manufacturer:
        label = f"{c.unit} = representative {c.family or 'unit'}" + (
            "" if c.entry_status == "approved" else " (unconfirmed)")
    else:
        label = f"{c.unit} = {c.manufacturer or '?'} {c.model or '(model unknown)'}"
    ask = None
    if c.representative and c.candidates:
        ask = {"q": f"Which make is {c.unit}? The documents name no make or model.", "field": "manufacturer",
               "options": [{"value": m, "label": m} for m in c.candidates[:8]]}
    return {"id": f"model:{c.unit}", "kind": "make_model", "label": label, "data": c.as_dict(), "src": c.src,
            "method": c.method, "conf": c.confidence, "status": c.status, "step": step, "ask": ask}


# ---------------------------------------------------------------------- evidence builders


def from_schedule(su) -> list[Evidence]:
    """Evidence from a schedule row (schedule_scan.ScheduleUnit)."""
    return [Evidence("schedule", su.manufacturer, su.model, src=su.src,
                     basis_of_design=[su.basis_of_design] if su.basis_of_design else [],
                     note=f"{su.schedule}, read by {su.how}")]


def from_spec(section) -> list[Evidence]:
    """Evidence from the specification section of the unit's family (spec.SpecSection)."""
    lead = section.lead if section else None
    if not lead:
        return []
    return [Evidence("spec", None, None, candidates=list(lead.manufacturers), basis_of_design=list(lead.basis_of_design),
                     src={"file": "specification", "page": lead.page, "section": section.number,
                          "title": section.title}, method="rule")]


def from_bms(device: dict, lib: Library, family: str | None = None) -> list[Evidence]:
    """Evidence from a BMS device (intake/bms.py alias data): its BACnet vendor id and model name. A device made by
    a controls manufacturer (a Johnson Controls FAC on an air handler) is the unit's controller, not the unit: it
    says nothing about the unit's make."""
    vid, model = device.get("vendor_id"), device.get("model_name")
    m = lib.by_vendor_id(vid if isinstance(vid, int) else None)
    if not (m or model):
        return []
    if m and family and family not in m.families:
        return []
    return [Evidence("bms", m.name if m else None, model or None, src=device.get("src", {}), method="rule",
                     note=f"BACnet vendor id {vid}" if m else "BACnet model name")]
