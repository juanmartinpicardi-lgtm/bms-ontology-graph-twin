"""What the models cost, per building: read from the `llm_calls` log, never estimated.

Every model call is one row in `llm_calls` (ai/calls.py). This module adds the rows up for one building (or for all
of them), with the split a person asks for: per setup step, per job and per model, and the cost per 1,000 points.
It only reads. Cost is shown, never capped (plan-workflow-ai §8.4).

Plain functions, no Streamlit, so the API layer calls them as they are:

    building_cost(store, "troop-d-crime-lab").as_dict()   # one building, JSON-ready
    all_costs(store)                                      # {building: BuildingCost}, one query
    calls_cost(store, [12, 13])                           # the calls of one agent answer

A building is the first part of a project id. The log's `project` column holds several spellings of it:

    troop-d-crime-lab/documents      the built project (and the setup's file reader)
    intake:troop-d-crime-lab         a guided setup's model calls
    intake:troop-d-crime-lab:bms     the same, when the caller says which step it is in

The step of a call comes from that last part when it is there, else from its job (a plan reading is the plans step).
A call whose step cannot be told (a point class asked before the step was recorded) goes to "setup".
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .db.store import Store

# The setup step each job belongs to. `point_class` runs in two steps: it is told by the project id, not here.
JOB_STEP = {"plan_meaning": "plans", "schedule_layout": "schedules", "sequence_read": "sequences",
            "submittal_read": "submittal", "point_bind": "bms", "bms_headers": "bms",
            "knowledge_extract": "knowledge", "document_digest": "knowledge",
            "agent_chat": "agent", "agent_reason": "agent", "agent_voice": "agent"}
STEP_LABELS = {"plans": "Floor plans", "schedules": "Equipment schedules", "sequences": "Sequences of operation",
               "submittal": "Controls submittal", "bms": "BMS export", "knowledge": "Documents and notes",
               "agent": "Agent answers", "setup": "Setup (step not recorded)", "other": "Other"}
STEP_ORDER = ["plans", "schedules", "sequences", "submittal", "bms", "knowledge", "setup", "agent", "other"]
SETUP_STEPS = {"plans", "schedules", "sequences", "submittal", "bms"}


def building_of(project: str | None) -> str:
    """The building a logged project id belongs to ("" when the call belongs to none)."""
    p = (project or "").strip()
    if p.startswith("intake:"):
        return p.split(":")[1]
    return p.split("/")[0]


def _step_of(project: str | None, job: str | None) -> str:
    p = (project or "").strip()
    if p.startswith("intake:") and p.count(":") >= 2:
        step = p.split(":", 2)[2]
        if step in STEP_LABELS:
            return step
    if job in JOB_STEP:
        return JOB_STEP[job]
    return "setup" if p.startswith("intake:") and job else "other"


@dataclass
class Line:
    """One row of a split: a step, a job or a model."""
    key: str
    label: str
    calls: int = 0
    failed: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0  # the calls' own time added up (calls that run side by side count each)
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0

    def add(self, r) -> None:
        self.calls += r["calls"]
        self.failed += r["failed"]
        self.cost_usd += r["cost"]
        self.seconds += r["seconds"]
        self.input_tokens += r["input_tokens"]
        self.output_tokens += r["output_tokens"]
        self.cached_tokens += r["cached_tokens"]

    @property
    def summary(self) -> str:
        return summary(self.calls, self.cost_usd, self.seconds)


@dataclass
class BuildingCost:
    building: str
    calls: int = 0
    failed: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    points: int | None = None            # the building's points, when known
    by_step: list[Line] = field(default_factory=list)
    by_job: list[Line] = field(default_factory=list)
    by_model: list[Line] = field(default_factory=list)

    @property
    def per_1000_points(self) -> float | None:
        return round(self.cost_usd / self.points * 1000, 4) if self.points else None

    def step(self, key: str) -> Line:
        return next((s for s in self.by_step if s.key == key), Line(key, STEP_LABELS.get(key, key)))

    @property
    def summary(self) -> str:
        return summary(self.calls, self.cost_usd, self.seconds)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["per_1000_points"] = self.per_1000_points
        return d


# ---- formatting ---------------------------------------------------------------------------------

def fmt_cost(usd: float) -> str:
    """$0.31, or $0.0042 when it is under a cent, so a cheap call is never shown as $0.00."""
    if usd and usd < 0.01:
        return f"${usd:.4f}"
    return f"${usd:,.2f}"


def fmt_time(seconds: float) -> str:
    s = round(seconds)
    if seconds < 1:
        return "under 1 s" if seconds else "0 s"
    if s < 60:
        return f"{s} s"
    m, s = divmod(s, 60)
    if m < 60:
        return f"{m} min" if s < 10 else f"{m} min {s} s"
    h, m = divmod(m, 60)
    return f"{h} h {m} min"


def summary(calls: int, cost_usd: float, seconds: float) -> str:
    """"41 calls, $0.31, 2 min", or "no model calls"."""
    if not calls:
        return "no model calls"
    return f"{calls} call{'s' if calls != 1 else ''}, {fmt_cost(cost_usd)}, {fmt_time(seconds)}"


# ---- reading the log ----------------------------------------------------------------------------

_GROUPED = ("SELECT project, job, model, COUNT(*) AS calls, SUM(ok = 0) AS failed, SUM(cost_usd) AS cost,"
            " SUM(latency_s) AS seconds, SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,"
            " SUM(cached_tokens) AS cached_tokens FROM llm_calls {where} GROUP BY project, job, model")


def _rows(store: Store, where: str = "", args: tuple = ()):
    for r in store.conn.execute(_GROUPED.format(where=where), args):
        yield {"project": r["project"], "job": r["job"], "model": r["model"], "calls": r["calls"],
               "failed": r["failed"] or 0, "cost": r["cost"] or 0.0, "seconds": r["seconds"] or 0.0,
               "input_tokens": r["input_tokens"] or 0, "output_tokens": r["output_tokens"] or 0,
               "cached_tokens": r["cached_tokens"] or 0}


def _line(table: dict[str, Line], key: str, label: str) -> Line:
    return table.setdefault(key, Line(key, label))


def _build(building: str, rows: list[dict], points: int | None) -> BuildingCost:
    out = BuildingCost(building, points=points)
    steps: dict[str, Line] = {}
    jobs: dict[str, Line] = {}
    models: dict[str, Line] = {}
    for r in rows:
        out.calls += r["calls"]
        out.failed += r["failed"]
        out.cost_usd += r["cost"]
        out.seconds += r["seconds"]
        out.input_tokens += r["input_tokens"]
        out.output_tokens += r["output_tokens"]
        out.cached_tokens += r["cached_tokens"]
        step = _step_of(r["project"], r["job"])
        _line(steps, step, STEP_LABELS[step]).add(r)
        job = r["job"] or "(no job)"
        _line(jobs, job, job).add(r)
        model = r["model"] or "(no model)"
        _line(models, model, model).add(r)
    out.by_step = sorted(steps.values(), key=lambda s: STEP_ORDER.index(s.key))
    out.by_job = sorted(jobs.values(), key=lambda j: -j.cost_usd)
    out.by_model = sorted(models.values(), key=lambda m: -m.cost_usd)
    return out


def points_of(store: Store, building: str) -> int:
    """The points in the building's graph: its richest project (a Haystack site has several inputs)."""
    rows = store.conn.execute("SELECT project, COUNT(*) FROM nodes WHERE kind = 'point' GROUP BY project").fetchall()
    return max((n for p, n in rows if building_of(p) == building), default=0)


def building_cost(store: Store, building: str, *, points: int | None = None) -> BuildingCost:
    """Total, per-step, per-job and per-model cost and time of one building. `building` is a building id or any
    project id of it. `points` is the building's point count; left out, it is counted from the graph (a setup that
    has built nothing yet passes its own count)."""
    building = building_of(building)
    rows = [r for r in _rows(store) if building_of(r["project"]) == building]
    if points is None:
        points = points_of(store, building) or None
    return _build(building, rows, points)


def all_costs(store: Store) -> dict[str, BuildingCost]:
    """Every building's cost from one pass over the log. Calls that belong to no building are under ""."""
    by: dict[str, list[dict]] = {}
    for r in _rows(store):
        by.setdefault(building_of(r["project"]), []).append(r)
    counts: dict[str, int] = {}
    for p, n in store.conn.execute("SELECT project, COUNT(*) FROM nodes WHERE kind = 'point' GROUP BY project"):
        b = building_of(p)
        counts[b] = max(counts.get(b, 0), n)
    return {b: _build(b, rows, counts.get(b) or None) for b, rows in by.items()}


def calls_cost(store: Store, call_ids: list[int]) -> Line:
    """The calls of one agent answer (TurnResult.calls): how many, what they cost, how long they took."""
    line = Line("answer", "Answer")
    ids = [int(i) for i in call_ids if i]
    if ids:
        marks = ",".join("?" * len(ids))
        for r in _rows(store, f"WHERE id IN ({marks})", tuple(ids)):
            line.add(r)
    return line


def calls_of(store: Store, building: str, limit: int = 2000) -> list[dict]:
    """One building's calls, newest first, each with its step (the Cost tab's list): when, what job and prompt, which
    model, tokens, cost, time, and whether it failed. The prompt and answer are cut to a preview; the log keeps them."""
    building = building_of(building)
    rows = store.conn.execute(
        "SELECT id, project, job, prompt, provider, model, cost_usd, latency_s, input_tokens, output_tokens,"
        " cached_tokens, ok, error, created_at, input, output FROM llm_calls"
        " WHERE project = ? OR project LIKE ? OR project LIKE ? ORDER BY id DESC",
        (building, f"{building}/%", f"intake:{building}%")).fetchall()
    out = []
    for r in rows:
        if building_of(r["project"]) != building:
            continue
        step = _step_of(r["project"], r["job"])
        out.append({"id": r["id"], "at": str(r["created_at"]), "project": r["project"], "step": step,
                    "step_label": STEP_LABELS[step], "job": r["job"] or "(no job)", "prompt": r["prompt"],
                    "provider": r["provider"], "model": r["model"] or "(no model)", "cost_usd": r["cost_usd"] or 0.0,
                    "seconds": r["latency_s"] or 0.0, "input_tokens": r["input_tokens"] or 0,
                    "output_tokens": r["output_tokens"] or 0, "cached_tokens": r["cached_tokens"] or 0,
                    "ok": bool(r["ok"]), "error": r["error"], "input": (r["input"] or "")[:1500],
                    "output": (r["output"] or "")[:1500]})
        if len(out) >= limit:
            break
    return out
