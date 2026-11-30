"""What the point schedule is built from, in one shape whatever the building.

Estimate mode reads only what a project has before any submittal: the units of the equipment schedules (with their
attributes and where the plans place them), the sequences of operation, and the text of the design drawings that the
schedules step was given (schedule notes and controls diagrams). As-built mode adds the controls submittal's points
and controllers and the BMS export's objects. All of it comes from the guided setup's facts (intake/state.py), with a
person's answers applied (`live=True`).

    inp = from_intake(Intake("troop-d-crime-lab"))            # a building being set up
    inp = from_package(TEST_PACKAGE, steps=("plans", "schedules", "sequences"))   # read a test package, rules only
"""
from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

PLANT_KINDS = {"chiller": ("CHW", "Chilled_Water_System"), "boiler": ("HW", "Hot_Water_System")}


def norm(tag: str) -> str:
    """A tag as the scoring and matching compare it: letters and digits only, leading zeros dropped (VAV01 = VAV-1)."""
    s = re.sub(r"[^A-Z0-9]", "", str(tag).upper())
    return re.sub(r"(?<=[A-Z])0+(?=\d)", "", s)


@dataclass
class Unit:
    tag: str
    family: str
    brick_class: str
    attrs: dict = field(default_factory=dict)
    floor: str = ""
    room: str = ""
    src: dict = field(default_factory=dict)       # file, page, sheet of the schedule row (or plan label)
    scheduled: bool = True
    note: str = ""
    parts: list[str] = field(default_factory=list)  # a plant: the units it runs

    @property
    def make(self) -> str:
        return str(self.attrs.get("make") or self.attrs.get("manufacturer") or "")

    @property
    def model(self) -> str:
        return str(self.attrs.get("model") or self.attrs.get("outdoor_model") or "")


@dataclass
class Page:
    file: str
    page: int
    sheet: str
    text: str


@dataclass
class Inputs:
    units: list[Unit]
    sequences: list[dict]                         # sequence facts' data: title, family, applies_to, sections
    pages: list[Page]                             # design drawings' text (schedules step files)
    source: str = ""                              # where the inputs came from, for the report
    seq_pages: list[Page] = field(default_factory=list)     # the sequences file's own text (for the model only)
    points: list[dict] = field(default_factory=list)        # as built: submittal point facts
    controllers: list[dict] = field(default_factory=list)   # as built: submittal controller facts
    bms: list[dict] = field(default_factory=list)           # as built: BMS object facts
    aliases: list[dict] = field(default_factory=list)       # BMS device -> unit

    @property
    def docs_text(self) -> str:
        return "\n".join(p.text for p in self.pages)

    def unit(self, tag: str) -> Unit | None:
        n = norm(tag)
        return next((u for u in self.units if norm(u.tag) == n), None)


def _split_unscheduled(eq: dict, placement: dict | None) -> list[tuple[str, str]]:
    """A tag drawn on the plans but in no schedule, labelled at N places on one sheet, is N units (EF-LAB drawn twice
    on the roof plan: EF-LAB-1, EF-LAB-2). Scheduled tags are one unit each: a schedule row is one unit."""
    tag = eq["tag"]
    if not placement:
        return [(tag, "")]
    labels = [o for o in placement["data"].get("occurrences") or [] if o.get("role") == "label"]
    if len(labels) < 2:
        return [(tag, "")]
    why = (f"{tag} is in no schedule and is labelled at {len(labels)} places on sheet "
           f"{placement['src'].get('sheet') or '?'}: counted as {len(labels)} units; confirm the quantity")
    return [(f"{tag}-{i}", why) for i in range(1, len(labels) + 1)]


def from_facts(equipment: list[dict], placements: list[dict], sequences: list[dict], pages: list[Page],
               source: str = "") -> Inputs:
    place = {p["data"].get("normal") or norm(p["data"].get("tag", "")): p for p in placements}
    units: list[Unit] = []
    for e in equipment:
        d = e["data"]
        if d.get("attrs", {}).get("from") == "riser":   # a unit the submittal's riser adds: not an estimate input
            continue
        p = place.get(d.get("normal") or norm(d["tag"]))
        scheduled = bool(d.get("schedule"))
        tags = [(d["tag"], "")] if scheduled else _split_unscheduled(d, p)
        for tag, why in tags:
            units.append(Unit(tag, d.get("family") or "", d.get("class") or "Equipment", dict(d.get("attrs") or {}),
                              (p or {}).get("data", {}).get("floor") or "", str((p or {}).get("data", {}).get("room") or ""),
                              dict(e.get("src") or {}), scheduled, why or d.get("note", "")))
    seqs = [s["data"] for s in sequences]
    # a plant the sequence runs as one (chillers or boilers with their pumps): one unit for its plant-level points
    for s in seqs:
        fams = {}
        for t in s.get("applies_to") or []:
            u = next((u for u in units if norm(u.tag) == norm(t)), None)
            if u:
                fams.setdefault(u.family, []).append(u.tag)
        for kind, (prefix, cls) in PLANT_KINDS.items():
            if fams.get(kind) and fams.get("pump"):
                tag = f"{prefix}-PLANT"
                if not any(u.tag == tag for u in units):
                    units.append(Unit(tag, "system", cls, {}, "", "", {"sheet": "", "file": ""}, False,
                                      f"the sequence “{s.get('title')}” runs {', '.join(fams[kind] + fams['pump'])} "
                                      "as one plant", parts=fams[kind] + fams["pump"]))
                s.setdefault("applies_to", []).append(tag)
    return Inputs(units, seqs, pages, source)


def _pages(files: list[tuple[Path, str]]) -> list[Page]:
    """Each page's text in the PDF's own reading order (a label's words stay together: "SUPPLY WATER TEMP")."""
    import pypdfium2 as pdfium

    from ..intake import pdfdoc
    out = []
    for path, name in files:
        if path.suffix.lower() != ".pdf":
            continue
        doc = pdfium.PdfDocument(path)
        try:
            for i in range(len(doc)):
                text = re.sub(r"\s+", " ", doc[i].get_textpage().get_text_range())
                out.append(Page(name, i, pdfdoc.sheet_number(pdfdoc.words(path, i)) or "", text))
        finally:
            doc.close()
    return out


def from_intake(it) -> Inputs:
    """A building's setup facts, with the person's answers applied."""
    live = lambda kind: it.facts(kind=kind, live=True)  # noqa: E731
    equipment = [e for e in live("equipment") if e.get("step") == "schedules"]
    files = [(it.path(f), f["name"]) for f in it.files("schedules")]
    inp = from_facts(equipment, live("placement"), live("sequence"), _pages(files), f"setup:{it.slug}")
    inp.seq_pages = _pages([(it.path(f), f["name"]) for f in it.files("sequences")])
    inp.points = [p for p in live("point")]
    inp.controllers = live("controller")
    inp.bms = live("bms_object")
    inp.aliases = live("alias")
    return inp


def from_package(package: Path, steps: tuple[str, ...] = ("plans", "schedules", "sequences"),
                 name: str = "I/O plan package") -> Inputs:
    """Read a test package's files with the setup's rule readers (no model) in a throwaway folder."""
    import os

    from ..intake import steps as setup_steps
    from ..intake.state import Intake
    old = os.environ.get("PM_AI")
    os.environ["PM_AI"] = "off"
    try:
        from ..ai.config import load_config
        load_config.cache_clear()
        with tempfile.TemporaryDirectory() as tmp:
            it = Intake.create(name, root=Path(tmp), test=True)
            for s in setup_steps.STEPS:
                if s.id in steps and s.test_file:
                    it.add_file(s.id, s.test_file, (package / s.test_file).read_bytes())
                    setup_steps.run(it, s.id, lambda m: None)
            inp = from_intake(it)
            inp.source = f"package:{package.name}"
            return inp
    finally:
        if old is None:
            os.environ.pop("PM_AI", None)
        else:
            os.environ["PM_AI"] = old
        from ..ai.config import load_config
        load_config.cache_clear()
