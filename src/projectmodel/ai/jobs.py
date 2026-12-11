"""The jobs models do, one entry per row of spec-ai-architecture §3: default model, contender, escalation, prompt and
output schema.

`run_job` calls the default model; output that fails the schema or the job's own check counts as a failure and goes
to the next model in the escalation list. Every attempt is logged by the router. The contender is used when a
bake-off asks for it explicitly (`model=`), and in place of the default and escalation models when this GCP project
has not enabled them (the router learns that from the first 404 / 403).

Jobs marked `planned` have no prompt yet: they document who will do the work and fail clearly if called.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import jsonschema

from ..db.store import Store
from .. import file_ai as _file_ai
from ..intake import sequence_ai as _sequence_ai
from ..equipment_library import fixes as _library_fixes
from ..equipment_library import seek as _library_seek
from ..systest import author as _systest_author
from ..iolist import ai as _point_schedule
from ..sketch import read as _sketch_read
from . import job_io as _io
from .calls import Router, default_router
from .providers import ModelError, ModelRequest, ModelUnavailable
from .prompts import load_prompt

Check = Callable[[Any, dict], str | None]  # (output, values) -> problem, or None when fine


@dataclass(frozen=True)
class Job:
    id: str
    title: str
    default: str | None                    # model key in ai.models, None: rules only
    contender: tuple[str, ...] = ()
    escalate: tuple[str, ...] = ()
    prompt: str | None = None              # prompt id in ai/prompts
    schema: dict | None = None             # typed JSON output
    check: Check | None = None
    max_tokens: int = 4000
    effort: str | None = None
    status: str = "planned"                # built | planned
    people: str = ""

    @property
    def chain(self) -> list[str]:
        return [m for m in (self.default, *self.escalate) if m]


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or list(props), "additionalProperties": False}


POINT_CLASS_SCHEMA = _obj({
    "class": {"type": ["string", "null"], "description": "One of the candidates, or null when none fits."},
    "confidence": {"type": "number", "description": "Probability the class is right, 0 to 1."},
    "why": {"type": "string"},
})


def _check_point_class(out: Any, values: dict) -> str | None:
    if out["class"] is not None and out["class"] not in values["candidate_list"]:
        return f"class {out['class']!r} is not one of the candidates"
    if not 0 <= out["confidence"] <= 1:
        return "confidence must be between 0 and 1"
    return None


POINT_BIND_SCHEMA = _obj({
    "pick": {"type": ["string", "null"], "description": "The id of the candidate BMS object (B1, B2...), or null."},
    "confidence": {"type": "number", "description": "Probability the answer is right, 0 to 1."},
    "why": {"type": "string"},
})


def _check_point_bind(out: Any, values: dict) -> str | None:
    """Candidates in, ids out (intake/binding.py): the pick is one of the ids given, or null."""
    if out["pick"] is not None and out["pick"] not in values["candidate_list"]:
        return f"pick {out['pick']!r} is not one of the candidates"
    if not 0 <= out["confidence"] <= 1:
        return "confidence must be between 0 and 1"
    return None


MEMORY_CURATOR_SCHEMA = _obj({"choices": {"type": "array", "items": _obj({
    "candidate": {"type": "string", "description": "A candidate id (C…)."},
    "option": {"type": "string", "description": "One of that candidate's option ids, as given (C1.names)."},
    "title": {"type": "string", "description": "The convention in one plain sentence, at most 140 characters."},
    "why": {"type": "string", "description": "Why, from the fixes and the dry run, in one or two sentences."},
})}})


def _check_memory_curator(out: Any, values: dict) -> str | None:
    """Candidates in, ids out (curator.py): the model picks one of the rules' options per candidate and phrases it.
    It never names a class or writes a pattern, so an unknown id is a failure."""
    options = values.get("option_ids", {})
    for c in out["choices"]:
        if c["candidate"] not in options:
            return f"{c['candidate']!r} is not a candidate"
        oid = c["option"].split(".", 1)[-1] if c["option"].startswith(c["candidate"] + ".") else None
        if oid not in options[c["candidate"]]:
            return f"{c['option']!r} is not an option of {c['candidate']}"
        if not c["title"].strip() or len(c["title"]) > 200:
            return "a title must be one sentence of at most 200 characters"
    return None


FLOOR_ID = r"^(L\d{1,2}|B\d|RF)$"
PLAN_MEANING_SCHEMA = _obj({
    "page_kind": {"type": "string", "enum": ["plan", "schedule", "sequence", "riser", "submittal", "other"]},
    "views": {"type": "array", "items": _obj({"floor": {"type": "string", "pattern": FLOOR_ID},
                                             "title": {"type": "string"}})},
    "rooms": {"type": "array", "items": _obj({
        "id": {"type": "string", "description": "A room label candidate id (R…)."},
        "name": {"type": "string", "description": "Copied from the words given with the candidate, or \"\"."},
        "floor": {"type": "string", "pattern": FLOOR_ID},
        "box": {"type": ["array", "null"], "items": {"type": "number"}, "minItems": 4, "maxItems": 4,
                "description": "[x0, top, x1, bottom] in PDF points, or null."},
        "confidence": {"type": "number"},
    })},
    "placements": {"type": "array", "items": _obj({
        "tag": {"type": "string", "description": "A tag candidate id (T…)."},
        "room": {"type": ["string", "null"], "description": "A room id from `rooms`, or null."},
        "floor": {"type": "string", "pattern": FLOOR_ID},
        "rel": {"type": "string", "enum": ["serves", "located_in"]},
        "confidence": {"type": "number"},
        "why": {"type": "string"},
    })},
})


def _check_plan_meaning(out: Any, values: dict) -> str | None:
    """Candidates in, ids out: an answer that names ids we never gave (beyond a stray one, which plan_ai drops and
    counts), or confidences outside 0..1, fails and escalates."""
    rooms, tags = set(values.get("room_ids", ())), set(values.get("tag_ids", ()))
    given = [r["id"] for r in out["rooms"]] + [p["tag"] for p in out["placements"]]
    unknown = [i for i in given if i not in rooms | tags]
    if given and len(unknown) > max(2, 0.1 * len(given)):
        return f"{len(unknown)} ids that are not candidates (e.g. {unknown[:3]})"
    if any(not 0 <= x["confidence"] <= 1 for x in [*out["rooms"], *out["placements"]]):
        return "confidence must be between 0 and 1"
    if out["page_kind"] == "plan" and (out["rooms"] or out["placements"]) and not out["views"]:
        return "a plan with rooms or placements needs at least one view and its floor"
    return None


PLAN_ROOMS_SCHEMA = _obj({
    "numbers": {"type": "array", "items": _obj({
        "id": {"type": "string", "description": "A room number id (N…)."},
        "kind": {"type": "string", "enum": ["room", "open_area", "not_a_room"]},
        "space": {"type": ["string", "null"], "description": "An unnumbered room id (U…) listed for this N, or null."},
        "confidence": {"type": "number"},
        "why": {"type": "string"},
    })},
})


def _check_plan_rooms(out: Any, values: dict) -> str | None:
    """Ids in, ids out: every number answered once, a room only from the ones listed for it, no room twice."""
    ids, near = list(values.get("number_ids", ())), values.get("near", {})
    got = [a["id"] for a in out["numbers"]]
    if sorted(got) != sorted(ids):
        return f"every number must be answered once (asked {len(ids)}, answered {len(got)})"
    given = [a["space"] for a in out["numbers"] if a["kind"] == "room"]
    if any(a["kind"] == "room" and a["space"] not in near.get(a["id"], ()) for a in out["numbers"]):
        return "a room that was not listed for its number"
    if len(given) != len(set(given)):
        return "one unnumbered room given to two numbers"
    if any(not 0 <= a["confidence"] <= 1 for a in out["numbers"]):
        return "confidence must be between 0 and 1"
    return None


JOBS: dict[str, Job] = {j.id: j for j in [
    # Check and revisit for the floor model (intake/plan_rooms.py): which unnumbered room a number drawn outside its
    # room names. Bake-off on the dev sets' floors against a key drawn up by eye: see docs/accuracy.md.
    # Two runs on the draft key of 21 numbers (4 Dec 2026, scripts/eval_plan_rooms.py): Opus 21 and 21, Hydrogen 21
    # and 19 (it mixed up the two rooms beside a stair), Argon 11 and 18 (right where it answered, but it named rooms
    # that were not listed and failed the check). Opus, about 3 cents a floor; Hydrogen stands in where Opus is off.
    Job("plan_rooms", "Floor plans: room outlines check", "opus", ("hydrogen",), (), prompt="plan_rooms",
        schema=PLAN_ROOMS_SCHEMA, check=_check_plan_rooms, max_tokens=6000, effort="low", status="built",
        people="Answer asks"),
    # Opus 5.5 is the only Claude model we use (ai/models.py): each Fable or Sonnet slot is Opus; a job that ran on
    # Haiku (cheap, many calls) runs on its Gemini contender and escalates to Opus.
    # Gemini reads the page image with our candidates (intake/plan_ai.py). Argon is the default since 2026-11-29: it
    # scores 89.1% on the dev sets against Hydrogen's 82.6% (below the 85% floor), for about a cent more per building.
    Job("plan_meaning", "Floor plans: meaning", "argon", ("hydrogen",), ("opus",), prompt="plan_meaning",
        schema=PLAN_MEANING_SCHEMA, check=_check_plan_meaning, max_tokens=16000, effort="low", status="built",
        people="Answer asks"),
    # Q1 bake-off (2026-11-30, scripts/eval.py jobs, docs/accuracy.md):
    # Hydrogen 100% of 397 values, Opus 98.7, Argon 90.4.
    Job("schedule_layout", "Schedules: draft a layout per firm", "hydrogen", ("argon",), ("opus",),
        prompt="schedule_layout", schema=_io.SCHEDULE_LAYOUT_SCHEMA, check=_io.check_schedule_layout,
        max_tokens=3000, effort="low", status="built", people="Approve the layout"),
    # Hydrogen: best on the Troop D bake-off. Prompt v2 with whole sections (2026-11-30), three fresh runs: F1 93.6,
    # 98.5, 98.5, against Opus 92.4/92.1/93.6, Argon 91.2/92.1/95.3 and the best vote (Argon + Hydrogen) 94.1/96.2/97.8
    # at twice the cost. Escalates to Opus when its answer fails the checks; Argon stands in when neither answers.
    # Schema and check: intake/sequence_ai.py.
    Job("sequence_read", "Sequences", "hydrogen", ("argon",), ("opus",), prompt="sequence_read",
        schema=_sequence_ai.SCHEMA, check=_sequence_ai.check, max_tokens=32000, effort="low", status="built",
        people="Confirm the logic"),
    # Q1 bake-off (2026-11-30, scripts/eval.py jobs, docs/accuracy.md):
    # a three-way tie at 100% of 138 riser items; Hydrogen is the
    # cheapest ($0.06 a page set against Argon's $0.07 and Opus's $0.10). 16k tokens: 8k cut its riser off.
    Job("submittal_read", "Controls submittal", "hydrogen", ("argon",), ("opus",), prompt="submittal_read",
        schema=_io.SUBMITTAL_READ_SCHEMA, check=_io.check_submittal_read, max_tokens=16000, effort="low",
        status="built", people="Answer asks"),
    # Q1 bake-off (2026-11-30, scripts/eval.py jobs, docs/accuracy.md):
    # a three-way tie at 100% of 72 fields; Hydrogen is the cheapest.
    Job("bms_headers", "BMS export: unknown headers", "hydrogen", ("argon",), ("opus",), prompt="bms_headers",
        schema=_io.BMS_HEADERS_SCHEMA, check=_io.check_bms_headers, max_tokens=2000, effort="low", status="built"),
    # Argon (live: right class on the sample point, 4.7 s, $0.0023 a point vs Hydrogen's 17 s, $0.0037); the setup's
    # vote adds Opus as the second family (ai/jobs.run_vote).
    Job("point_class", "Point → class", "argon", (), ("opus",), prompt="point_class", schema=POINT_CLASS_SCHEMA,
        check=_check_point_class, max_tokens=1000, effort="low", status="built",
        people="Review below the threshold"),
    # Q1 bake-off (2026-11-30, scripts/eval.py jobs, docs/accuracy.md):
    # a three-way tie at 100% of 83 units; Opus is the cheapest
    # here ($0.0025 a question: short answers) and the fastest.
    Job("same_unit", "Same unit across documents", "opus", ("argon",), ("hydrogen",), prompt="same_unit",
        schema=_io.PICK_SCHEMA, check=_io.check_pick, max_tokens=1000, effort="low", status="built",
        people="Confirm"),
    # W7: for a submittal point the rules could not bind, pick its BMS object from the device's free objects
    # (intake/binding.py). Hydrogen stands in when Argon does not answer.
    Job("point_bind", "Point binding: submittal point to BMS object", "argon", ("hydrogen",), ("opus",),
        prompt="point_bind", schema=POINT_BIND_SCHEMA, check=_check_point_bind, max_tokens=1000, effort="low",
        status="built", people="Confirm below the threshold"),
    # Q1 bake-off (2026-11-30, scripts/eval.py jobs, docs/accuracy.md):
    # Argon 99.6% of 445 options, Opus and Hydrogen 99.3.
    Job("equipment_variant", "Equipment 3D: pick the variant", "argon", ("hydrogen",), ("opus",),
        prompt="equipment_variant", schema=_io.VARIANT_SCHEMA, check=_io.check_variant, max_tokens=1500,
        effort="low", status="built"),
    # The learning loop (curator.py): the rules find repeated fixes and the patterns that cover them; the model only
    # picks one of those patterns per candidate and phrases the proposal. Q1 bake-off (2026-11-30, Alpha's learning
    # loop): Hydrogen and Argon 98.5% of 66 items, Opus 97.0, the rules' own choice 93.9; Hydrogen is the cheaper.
    Job("memory_curator", "Memory curator", "hydrogen", ("argon",), ("opus",),
        prompt="memory_curator", schema=MEMORY_CURATOR_SCHEMA, check=_check_memory_curator, max_tokens=4000,
        effort="low", status="built", people="Approve"),
    Job("agent_chat", "Agent, text", "opus", ("argon",), (), prompt="agent_chat", max_tokens=16000,
        effort="low", status="built", people="Ask, correct, confirm writes"),
    Job("agent_reason", "Agent, reasoning", "opus", ("argon",), (), prompt="agent_chat", max_tokens=32000,
        effort="high", status="built"),
    # Q1 bake-off (2026-11-30): a three-way tie at 100% of 30 phrases (prompt v2); Hydrogen is the cheapest.
    Job("name_resolve", "Name to entity, when rules are ambiguous", "hydrogen", ("argon",), ("opus",),
        prompt="name_resolve", schema=_io.PICK_SCHEMA, check=_io.check_pick, max_tokens=1000, effort="low",
        status="built"),
    # Q1 bake-off (2026-11-30, scripts/eval.py jobs, docs/accuracy.md):
    # a three-way tie at 100% of 21 questions; Hydrogen is the
    # cheapest.
    Job("snapshot_question", "Snapshot and photo questions", "hydrogen", ("argon",), ("opus",),
        prompt="snapshot_question", schema=_io.SNAPSHOT_SCHEMA, check=_io.check_snapshot, max_tokens=2000,
        effort="low", status="built"),
    # Any file a person gives (fileread.py reads it): the knowledge it teaches, each item quoting the file, for the
    # person to confirm (file_ai.py); and what a project document is, for the Documentation page.
    # Q1 bake-off (2026-11-30, scripts/eval.py jobs, docs/accuracy.md):
    # Argon 91.5%, Hydrogen 89.0, Opus 83.3 (Troop D's submittal).
    Job("knowledge_extract", "Knowledge from any file", "argon", ("hydrogen",), ("opus",), prompt="knowledge_extract",
        schema=_file_ai.KNOWLEDGE_SCHEMA, check=_file_ai.check_knowledge, max_tokens=8000, effort="low",
        status="built", people="Confirm each rule and note"),
    # Q1 bake-off (2026-11-30, scripts/eval.py jobs, docs/accuracy.md):
    # Hydrogen and Opus 100% of 19 files, Argon 94.7; Hydrogen is
    # the cheaper.
    Job("document_digest", "Documents: what a file is", "hydrogen", ("argon",), ("opus",), prompt="document_digest",
        schema=_file_ai.DIGEST_SCHEMA, check=_file_ai.check_digest, max_tokens=3000, effort="low", status="built",
        people="Change the category if wrong"),
    # Equipment library (equipment_library/seek.py): a make and model's public documents read into a proposed entry,
    # protocols and point list with page citations, for a person to approve once.
    # Q1 bake-off (2026-11-30): Opus 100% of 68 objects, Argon and Hydrogen 86.8 (sibling classes: Fan_Command for a
    # start/stop). Argon escalates, so a project without Opus still gets an answer.
    Job("library_seek", "Equipment library: read a model's documents", "opus", ("hydrogen",), ("argon",),
        prompt="library_seek", schema=_library_seek.SCHEMA, check=_library_seek.check_seek, max_tokens=32000,
        effort="low", status="built", people="Approve the entry"),
    # Equipment library Fixes tab (equipment_library/fixes.py): alarms and fault finding from the pages of a service or
    # installation manual that rules pick, each row citing document and page. Opus first (the strongest reader of
    # manual tables, no cost limit); Argon escalates. Bake-off: scripts/eval.py library_fixes (docs/accuracy.md).
    Job("library_fixes", "Equipment library: alarms and fault finding", "opus", ("hydrogen",), ("argon",),
        prompt="library_fixes", schema=_library_fixes.SCHEMA, check=_library_fixes.check_fixes, max_tokens=32000,
        effort="low", status="built", people="Confirm the fixes"),
    # D3 point schedule, estimate mode (iolist/ai.py): counts and points the rules leave, per unit type, from a short
    # candidate list with a reason. Opus first (no cost limit, the strongest reader of drawing text); Argon escalates.
    Job("point_schedule", "Point schedule: what the rules leave", "opus", ("hydrogen",), ("argon",),
        prompt="point_schedule", schema=_point_schedule.SCHEMA, check=_point_schedule.check, max_tokens=8000,
        effort="low", status="built", people="Confirm each proposed point"),
    # D10: a sketch, single line or riser read as a topology (sketch/read.py): the image with a short candidate list;
    # the rules then settle tags, media and relations. Default from the bake-off on tests/fixtures/sketches.
    # Equipment library pictures (equipment_library/pictures.py): Nano Banana 3 draws each item; this check keeps a
    # picture only with no logo or readable text, the right kind of equipment, one product on an empty background.
    # Argon first: the strongest at finding things in a picture (docs/research-floor-plans.md §3).
    Job("library_picture_check", "Library pictures: no logo or text, right equipment", "argon", (), ("hydrogen", "opus"),
        prompt="library_picture_check", schema=_obj({
            "logo_or_text": {"type": "boolean", "description": "Any logo, brand, model number or readable text."},
            "text_seen": {"type": "string", "description": "What text or logo was seen, empty when none."},
            "shows_expected": {"type": "boolean", "description": "It shows the kind of equipment asked for."},
            "single_object": {"type": "boolean", "description": "One product (or matched set) on an empty background."},
            "why": {"type": "string", "description": "One sentence on what the picture shows."}}),
        max_tokens=1500, status="built", people="A person can replace a picture on the library page"),
    Job("sketch_read", "Sketches, single lines and risers", "opus", ("argon", "hydrogen"), ("argon",),
        prompt="sketch_read", schema=_sketch_read.SCHEMA, check=_sketch_read.check, max_tokens=16000, effort="low",
        status="built", people="Confirm each proposed unit and link"),
    # Q1 bake-off (2026-11-30, leave one out over the library, scored by simulation on Troop D): Argon 98.6% of 70
    # items, Hydrogen 90.0, Opus 74.3 (7 of 25 answers miss a required field or a valid window).
    Job("systest_scenario", "System test: scenario from a sentence", "argon", ("hydrogen",), ("opus",),
        prompt="systest_scenario", schema=_systest_author.SCHEMA, check=_systest_author.check, max_tokens=6000,
        effort="low", status="built", people="Confirm the proposed scenario"),
]}


def get_job(job_id: str) -> Job:
    if job_id not in JOBS:
        raise KeyError(f"unknown job {job_id!r}; known: {sorted(JOBS)}")
    return JOBS[job_id]


@dataclass
class JobResult:
    job: str
    output: Any                 # validated JSON, or text when the job has no schema
    model: str                  # model key that produced it
    attempts: list[dict] = field(default_factory=list)  # one per model tried: model, call id, problem
    cost_usd: float = 0.0
    latency_s: float = 0.0

    @property
    def escalated(self) -> bool:
        return len(self.attempts) > 1


def job_request(job_id: str, values: dict, user_content: list | None = None):
    """The request a job sends for these values, and its prompt (the same for every model in the chain)."""
    job = get_job(job_id)
    if job.status != "built" or not job.prompt:
        raise ModelError(f"job {job_id!r} is planned, not built yet")
    prompt = load_prompt(job.prompt)
    system, user = prompt.render(**{k: v for k, v in values.items() if isinstance(v, (str, int, float))})
    content: Any = user if not user_content else [{"type": "text", "text": user}, *user_content]
    req = ModelRequest(system=system, messages=[{"role": "user", "content": content}], max_tokens=job.max_tokens,
                       json_schema=job.schema, effort=job.effort)
    return req, prompt


def check_output(job_id: str, out: Any, values: dict) -> str | None:
    """Why this output fails the job's schema or check, or None when it passes."""
    job = get_job(job_id)
    if job.schema:
        try:
            jsonschema.validate(out, job.schema)
        except jsonschema.ValidationError as e:
            return f"schema: {e.message}"
    return job.check(out, values) if job.check else None


def run_job(job_id: str, values: dict, *, router: Router | None = None, store: Store | None = None,
            project: str = "", revision: int = 0, model: str | None = None, user_content: list | None = None
            ) -> JobResult:
    """Run a job on its default model, escalating while the output fails the checks.

    values fill the prompt's placeholders (extra keys are available to the job's check). user_content, when given,
    is sent as the user message's content blocks (images, PDFs) after the rendered user text.
    Raises ModelUnavailable when no model can be called, ModelError when every model in the chain failed."""
    job = get_job(job_id)
    router = router or default_router()
    req, prompt = job_request(job_id, values, user_content)
    result = JobResult(job_id, None, "")
    for key in ([model] if model else job.chain + list(job.contender)):
        if not model and key in router.not_enabled:
            continue
        if not model and key in job.contender and any(a["model"] not in router.not_enabled for a in result.attempts):
            break  # the contender stands in only for models this project has not enabled
        problem = None
        try:
            resp = router.call(key, req, job=job_id, prompt=prompt.ref, store=store, project=project,
                               revision=revision)
        except ModelUnavailable:
            raise
        except ModelError as e:
            result.attempts.append({"model": key, "call": None, "problem": str(e)})
            continue
        result.cost_usd += resp.cost_usd
        result.latency_s += resp.latency_s
        out = resp.json if job.schema else resp.text
        problem = check_output(job_id, out, values)
        result.attempts.append({"model": key, "call": resp.call_id, "problem": problem})
        if problem is None:
            result.output, result.model = out, key
            return result
    raise ModelError(f"{job.title}: every model failed: "
                     + "; ".join(f"{a['model']}: {a['problem']}" for a in result.attempts))


# Voting (plan-delivery §6.8 item 3) --------------------------------------------------------------------------------
# Two models answer the same question on their own, ideally from two families (Claude and Gemini). When they pick the
# same id, the answer is more likely right and its confidence rises; when they differ, the fact goes to a person.
# The combined confidence is raw: each caller calibrates it on the vote's own strata (`calibration.vote_keys`), so an
# agreement band is auto-accepted only when the dev sets show it is right that often.

VOTE_KEYS = {"point_class": "class", "point_bind": "pick"}  # jobs that answer with one id
VOTE_POOL = ("opus", "argon", "hydrogen")  # strongest first, both families (Opus is our only Claude model)
SPLIT_CAP = 0.5  # a disagreement never reaches auto-accept, whatever the calibration says


def vote_pair(job_id: str, router: Router, models: list[str] | None = None) -> list[str]:
    """The two models that vote on a job: `models` as given, else the strongest enabled pair (`Router.pick_pair`)."""
    if models:
        return list(models)[:2]
    job = get_job(job_id)
    return router.pick_pair([*VOTE_POOL, *job.chain, *job.contender])


def combine_votes(job_id: str, answers: dict[str, Any]) -> dict:
    """One answer from each model's output (None for a model that failed), as the job's output plus `vote`:
    {models, answers: model -> id, agree: True | False | None (one answer only)}.

    agree   both picked the same id (or both said none): confidence 1 - (1 - a)(1 - b), the chance that not both are
            wrong if they erred independently. Raw: it is calibrated on the vote's agreement stratum before use.
    split   the more confident answer, its confidence capped at SPLIT_CAP: a person decides.
    one     only one model answered: its answer as it is (agree None), calibrated as a single model."""
    field_ = VOTE_KEYS[job_id]
    got = {m: o for m, o in answers.items() if o is not None}
    ids = {m: o.get(field_) for m, o in got.items()}
    vote = {"models": list(answers), "answers": ids, "agree": None}
    if not got:
        return {field_: None, "confidence": 0.0, "why": "no model answered", "vote": vote}
    best_m = max(got, key=lambda m: float(got[m]["confidence"]))
    out = dict(got[best_m])
    if len(got) < 2:
        return {**out, "vote": vote}
    a, b = (float(o["confidence"]) for o in list(got.values())[:2])
    if len(set(ids.values())) == 1:
        vote["agree"] = True
        out["confidence"] = round(1 - (1 - a) * (1 - b), 4)
    else:
        vote["agree"] = False
        out["confidence"] = round(min(float(out["confidence"]), SPLIT_CAP), 4)
    out["why"] = " | ".join(f"{m}: {o.get('why', '')}" for m, o in got.items())
    return {**out, "vote": vote}


def run_vote(job_id: str, values: dict, *, models: list[str] | None = None, router: Router | None = None,
             store: Store | None = None, project: str = "", revision: int = 0, user_content: list | None = None
             ) -> JobResult:
    """Run a one-id job on two models, each on its own (`run_job` with `model=`, no escalation: each attempt is
    logged), and combine their answers (`combine_votes`). `result.model` is "vote:<a>+<b>". Raises ModelUnavailable
    when nothing can be called, ModelError when both models failed."""
    if job_id not in VOTE_KEYS:
        raise ModelError(f"job {job_id!r} answers with more than one id; it has no vote")
    router = router or default_router()
    pair = vote_pair(job_id, router, models)
    result = JobResult(job_id, None, "vote:" + "+".join(pair))
    answers: dict[str, Any] = {}
    for m in pair:
        try:
            r = run_job(job_id, values, router=router, store=store, project=project, revision=revision, model=m,
                        user_content=user_content)
            answers[m] = r.output
            result.attempts += r.attempts
            result.cost_usd += r.cost_usd
            result.latency_s += r.latency_s
        except ModelError as e:
            answers[m] = None
            result.attempts.append({"model": m, "call": None, "problem": str(e)})
    if all(v is None for v in answers.values()):
        raise ModelError(f"{get_job(job_id).title}: both voters failed: "
                         + "; ".join(f"{a['model']}: {a['problem']}" for a in result.attempts))
    result.output = combine_votes(job_id, answers)
    return result
