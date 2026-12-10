"""The guided setup: which document each step asks for, what it builds, and running its reader.

Each reader gets what earlier steps established, with the person's answers applied: the schedules are checked against
the tags on the plans, the sequences against the scheduled units, the submittal's rooms against the plan placements,
the BMS against the submittal. A step can be re-read after earlier answers change; answers are kept.
"""
from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from . import (binding, bms, coverage, floor_geometry, floorplans, knowledge, page_pick, pdfdoc, plan_ai, point_ai,
               schedules, sequence_text, submittal)
from .state import Intake

ROOT = Path(__file__).resolve().parents[3]
TEST_PACKAGE = ROOT / "test_packages/troop_d"


@dataclass(frozen=True)
class Step:
    id: str
    n: int
    title: str
    ask: str
    types: tuple[str, ...]
    builds: str
    looks_for: str
    test_file: str = ""
    needs: tuple[str, ...] = field(default=())


STEPS = [
    Step("plans", 1, "Floor plans", "Upload the floor plans", ("pdf",),
         "Floors and rooms of the building, and the room each unit sits in or serves.",
         "One sheet per level with room names and numbers, and the equipment tags (VAV-1, AHU-1…).",
         "1_floor_plans.pdf"),
    Step("schedules", 2, "Equipment schedules", "Upload the equipment schedules", ("pdf",),
         "Every unit with its make, model and capacities, its Brick class, and the first connections "
         "(which AHU feeds which box, chilled water from pumps and chillers).",
         "Schedule sheets (M-401 style), and piping or control diagrams if you have them.",
         "2_equipment_schedules.pdf", ("plans",)),
    Step("sequences", 3, "Sequences of operation", "Upload the sequence of operations", ("pdf",),
         "One sequence per equipment type, with its control sections and setpoints, applied to every unit of that "
         "type; gaps and conflicts with the schedules.",
         "The BAS sequence sheet or the sequence section of the specification.",
         "3_sequences.pdf", ("schedules",)),
    Step("submittal", 4, "Controls submittal", "Upload the controls submittal", ("pdf",),
         "Controllers and their network, every point with a Brick class, and a second opinion on which room each "
         "box serves.",
         "The temperature controls contractor's submittal: riser, point schedules, room schedule.",
         "4_controls_submittal.pdf", ("schedules",)),
    Step("bms", 5, "BMS export", "Upload the BMS export", ("csv",),
         "Which BMS device is which unit, and whether the BMS has every point the submittal promised.",
         "A point list exported from the BMS (CSV), one row per object.",
         "5_bms_export.csv", ("submittal",)),
    Step("review", 6, "Review and finish", "Check what was built", (),
         "The building as a knowledge graph: what is confirmed, what is left, and how it scores against the "
         "answer key when there is one.", ""),
]
BY_ID = {s.id: s for s in STEPS}


class Stages:
    """The stages of one reading, said as they start and end: what runs (rules, or a job and the model it tries
    first), how long it took. The browser lists them live, and the model calls of each stage under it, with their
    cost and time (api/setup.py streams `stage` and `call` events)."""

    def __init__(self, emit=None, prefix: str = "s"):
        self.emit = emit or (lambda **_: None)
        self.n = 0
        self.prefix = prefix  # stage ids are prefix + n: two Stages in one run need two prefixes

    @contextmanager
    def __call__(self, title: str, job: str | None = None, detail: str = ""):
        from ..ai.calls import job_model
        self.n += 1
        sid, t0 = f"{self.prefix}{self.n}", time.perf_counter()
        by = job_model(job) if job else "rules"
        self.emit(id=sid, title=title, by=by, job=job, detail=detail, state="running")
        said = {"detail": detail}  # a stage may say what it found when it ends: said["detail"] = "12 drawings"
        # ...and how far it is while it runs: said["progress"]("3 of 12: Point schedule", done=2, of=12, left=40), where
        # `left` is the seconds still to go when the stage can tell (the browser draws a bar and "about 40 s left")
        said["progress"] = lambda d, **far: self.emit(id=sid, title=title, by=by, job=job, detail=d, state="running",
                                                       **{k: v for k, v in far.items() if v is not None})
        try:
            yield said
        except Exception as e:
            self.emit(id=sid, title=title, by=by, job=job, detail=str(e)[:300], state="failed",
                      seconds=round(time.perf_counter() - t0, 2))
            raise
        self.emit(id=sid, title=title, by=by, job=job, detail=said["detail"], state="done",
                  seconds=round(time.perf_counter() - t0, 2))


def page_progress(said: dict, batch: int | None = None, typical: float | None = None):
    """How far the plan reader is, for the stage (ux-review D4): "Page 3 of 6 read" and the seconds left. The pages are
    asked `batch` at a time and one usually takes `typical` seconds (the call log's median), so the whole reading takes
    about that per round; past it, the pages still out are said to be nearly back."""
    batch = batch or plan_ai.BATCH
    typical = typical if typical is not None else plan_ai.typical_seconds()
    t0 = time.perf_counter()

    def on(done: int, of: int) -> None:
        spent = time.perf_counter() - t0
        left = max(5, round(typical * -(-of // batch) - spent)) if done < of else None
        text = f"Page {done} of {of} read" if done else f"Reading {of} page{'s' if of != 1 else ''} at once"
        said["progress"](text, done=done, of=of, left=left)
    return on


def run(it: Intake, step_id: str, log, stage=None) -> int:
    """Read the step's files with what the earlier steps established. Returns the number of facts. `stage(**event)`
    hears each stage start and end (Stages)."""
    lines: list[str] = []
    stages = Stages(stage)

    def say(msg: str) -> None:
        lines.append(msg)
        log(msg)

    with stages("Your rules for this building", detail="tags, terms and notes added in the setup"):
        knowledge.apply(it)
    if not it.files(step_id):
        it.clear_step(step_id)
        return 0
    # the pages a person picked for this step (page_pick.py): only those are read, with the file's own page numbers
    files, picks = [], {}
    for f in it.files(step_id):
        path, name, p = it.path(f), f["name"], it.pick(step_id, f["name"])
        if p is not None and path.suffix.lower() == ".pdf":
            if not p["pages"]:
                say(f"{name}: no page picked for this step, not read")
                continue
            picks[path] = p["pages"]
            say(f"{name}: reading pages {page_pick.ranges(p['pages'])} ({len(p['pages'])} of "
                f"{pdfdoc.page_count(path)}), picked by {p['by']}")
        files.append((path, name))
    with pdfdoc.only(picks):
        live = lambda kind: it.facts(kind=kind, live=True)  # noqa: E731
        if step_id == "plans":
            facts = []
            for path, name in files:
                say(f"Reading {name}…")
                with stages(f"Floor plans by rule: {name}", detail="levels, rooms, room numbers and equipment tags"):
                    read = floorplans.read(path, name, say)
                # the AI plan reader (plan_meaning) checks and adds to the rules' reading; nothing when PM_AI=off
                with stages(f"Floor plans, what each page means: {name}", job="plan_meaning",
                            detail="the page image read with the rules' candidates") as said:
                    plan_ai.refine(path, name, read, say, project=f"intake:{it.slug}",
                                   cache=it.s.setdefault("ai_plan_meaning", {}), progress=page_progress(said))
                # walls, door openings and room outlines, copied from the page's own lines (floor_model.py); a drawing
                # style named on one sheet is used on the building's other sheets
                with stages(f"Walls and room outlines from the drawing's lines: {name}",
                            detail="which lines are walls, each room's outline, and the room each unit is inside"):
                    styles = it.s.setdefault("line_styles", {})
                    styles.update(floor_geometry.add(path, name, read, say, styles=styles,
                                                     human_roles=it.s.get("line_roles", {}).get(name),
                                                     project=f"intake:{it.slug}",
                                                     room_answers=it.s.get("room_spaces", {}).get(name)))
                facts += read
        elif step_id == "schedules":
            plan = {p["data"]["normal"]: p for p in live("placement")}
            with stages("Equipment schedules and flow diagrams by rule", detail="units, their families and what feeds what"):
                facts = schedules.read(files, plan, say)
        elif step_id == "sequences":
            with stages("Sequences of operation by rule", detail="one sequence per unit type, its sections and setpoints"):
                facts = sequence_text.read(files, [e for e in live("equipment")], say)
        elif step_id == "submittal":
            with stages("Controls submittal by rule", detail="controllers, their network, points and rooms"):
                facts = submittal.read(files, live("equipment"), live("placement"), say)
        elif step_id == "bms":
            facts = []
            for path, name in files:
                # the BMS objects the rules cannot bind go to the point_bind job; nothing when PM_AI=off
                with stages(f"BMS export: rules, then a model for the objects they cannot bind: {name}", job="point_bind",
                            detail="which BMS device is which unit, and each object's point"):
                    facts += bms.read(path, name, live("equipment"), live("controller"), live("point"), say,
                                      ai=binding.AI(project=f"intake:{it.slug}", cache=it.s.setdefault("ai_point_bind", {})))
        else:
            facts = []
        if step_id in ("submittal", "bms"):  # points the rules leave unsure: the point_class job proposes a class
            with stages("Point classes the rules are unsure of", job="point_class", detail="a Brick class per point"):
                point_ai.refine(facts, live("equipment"), say, project=f"intake:{it.slug}:{step_id}",  # the step: costs.py
                                cache=it.s.setdefault("ai_point_class", {}))
        with stages("Coverage check", detail="never end with nothing found and nothing said"):
            gaps = coverage.check(step_id, facts, files)
        for g in gaps:
            say(f"Coverage: {g['label']}")
        facts += gaps
        auto = sum(1 for f in facts if f["conf"] >= 0.9 and not f.get("ask"))
        asks = sum(1 for f in facts if f.get("ask"))
        say(f"Done: {len(facts)} facts — {auto} accepted by rule, {asks} questions for you, "
            f"{len(facts) - auto - asks} proposed and waiting for another source.")
        with stages("Saving the facts", detail=f"{len(facts)} facts, with their source and confidence"):
            it.set_step(step_id, facts, lines)
        return len(facts)


def stale(it: Intake, step_id: str) -> list[str]:
    """Earlier steps changed (re-read, or answered) after this one was read: this one may need re-reading."""
    if not it.done(step_id):
        return []
    t = it.read_at(step_id)
    out = [BY_ID[n].title for n in BY_ID[step_id].needs if it.changed_since(n, t)]
    if any(p["at"] > t for p in it.s.get("picks", {}).get(step_id, {}).values()):
        out.append("The pages you picked")
    return out + (["The rules you added"] if knowledge.rules_at(it) > t else [])
