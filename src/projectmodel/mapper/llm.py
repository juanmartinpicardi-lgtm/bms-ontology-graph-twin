"""The mapper's model step, used only for points the rules leave unsure.

The provider is given a short candidate list (never the full Brick list) and must pick one of those candidates or
none. Providers:

  none     no calls, no cost; leftovers go to human review as they are (the default)
  vertex   the `point_class` job in `projectmodel.ai` (its default model on Vertex AI, escalating to Opus 5.5)
  opus     the same job on Opus 5.5 (also argon, hydrogen, vote, vote:a+b: for the bake-off)
  vote     two models answer on their own (`ai.jobs.run_vote`): agreement raises the confidence, a split goes to review

A provider that logs its own calls (`logs_calls = True`) is bound to the store, project and revision before the
run, so every attempt (escalations included) is one row in llm_calls; otherwise the mapper logs the answer.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol

from rdflib import URIRef
from rdflib.namespace import RDFS, SKOS


@dataclass
class LLMRequest:
    name: str
    path: str | None
    equipment_class: str | None
    candidates: list[str]


@dataclass
class LLMAnswer:
    cls: str | None  # one of the candidates, or None
    confidence: float
    raw_output: str
    cost_usd: float
    latency_s: float
    model: str | None


class LLMProvider(Protocol):
    name: str

    def classify_point(self, req: LLMRequest) -> LLMAnswer | None:
        """Return None when the provider makes no call at all."""


class NoLLM:
    """Default: no calls, no cost. Leftovers go to human review as they are."""

    name = "none"

    def classify_point(self, req: LLMRequest) -> LLMAnswer | None:
        return None


def class_definition(km, cls: str) -> str:
    """A one-line definition of a class from Brick (or the BA extension), for a candidate list."""
    if km is None or cls not in km.classes:
        return ""
    uri = km.uri(cls)
    for pred in (SKOS.definition, RDFS.comment):
        for o in km.graph.objects(URIRef(uri), pred):
            text = " ".join(str(o).split())
            return text[:200]
    return ""


MAX_CANDIDATES = 15
_FUNCTIONS = ("Sensor", "Setpoint", "Command", "Status", "Alarm")


def _stem(cls: str) -> str | None:
    """"Occupancy_Status" -> "Occupancy" (the quantity without the function), None for a bare function."""
    for f in _FUNCTIONS:
        if cls.endswith("_" + f):
            return cls[: -len(f) - 1]
    return None


def widen(km, cands: list[str], template=None, functions: tuple[str, ...] = (), limit: int = MAX_CANDIDATES
          ) -> list[str]:
    """A name-ranked candidate list, plus what the name alone cannot reach (plan-delivery §6.8 item 5):

    - the classes of every slot of the equipment's template that holds a candidate (a VAV's occupancy slot offers
      Occupancy_Command next to Occupancy_Status), and the template's slot classes of the point's function
      (`functions`, from its object type: a pump's binary input offers Run_Status);
    - the parent of the first candidate in the subset (a key may be coarser than the name);
    - the same quantity with the other functions (Damper_Position_Command offers Damper_Position_Sensor).
    The name's own ranking comes first; additions follow in that order, up to `limit`. Only classes of the model."""
    out = list(dict.fromkeys(c for c in cands if c in km.classes))
    adds: list[str] = []
    if template is not None:
        for slot in template.slots:
            if set(slot.classes) & set(out):
                adds += slot.classes
        if functions:
            adds += [c for slot in template.slots for c in slot.classes
                     if any(c == f or c.endswith("_" + f) for f in functions)]
    if out and (info := km.classes.get(out[0])) and info.subset_parent:
        adds.append(info.subset_parent)
    for c in list(out[:3]):
        if stem := _stem(c):
            adds += [f"{stem}_{f}" for f in _FUNCTIONS if f"{stem}_{f}" != c]
    for c in adds:
        if c in km.classes and c not in out:
            out.append(c)
    return out[:limit]


class JobClassifier:
    """Runs the `point_class` job. Points it cannot call a model for (no credentials) stay with the rules' guess."""

    logs_calls = True

    def __init__(self, km=None, model: str | None = None, router=None):
        from ..ai.calls import default_router

        self.km, self.model = km, model
        self.router = router or default_router()
        self.name = f"vertex:{model or 'point_class'}"
        self.store, self.project, self.revision = None, "", 0
        self.unavailable: str | None = None

    def bind(self, store, project: str, revision: int) -> None:
        self.store, self.project, self.revision = store, project, revision

    def classify_point(self, req: LLMRequest) -> LLMAnswer | None:
        from ..ai.jobs import run_job
        from ..ai.providers import ModelError, ModelUnavailable

        if self.unavailable or not req.candidates:
            return None
        lines = []
        for c in req.candidates:
            d = class_definition(self.km, c)
            lines.append(f"- {c}" + (f": {d}" if d else ""))
        values = {"name": req.name, "path": req.path or "(none)", "equipment_class": req.equipment_class or "(unknown)",
                  "candidates": "\n".join(lines), "candidate_list": req.candidates}
        voting = bool(self.model and self.model.startswith("vote"))
        try:
            if voting:
                from ..ai.jobs import run_vote
                pair = self.model.split(":", 1)[1].split("+") if ":" in self.model else None
                res = run_vote("point_class", values, models=pair, router=self.router, store=self.store,
                               project=self.project, revision=self.revision)
            else:
                res = run_job("point_class", values, router=self.router, store=self.store, project=self.project,
                              revision=self.revision, model=self.model)
        except ModelUnavailable as e:
            self.unavailable = str(e)  # stop trying for the rest of the run
            return None
        except ModelError as e:
            return LLMAnswer(None, 0.0, str(e), 0.0, 0.0, self.model)
        from ..calibration import calibrate_model, calibrate_vote

        out = res.output
        # The model's own number stays in llm_calls; the mapper gets it calibrated for this job and model (a vote: on
        # its agreement stratum).
        agree = (out.get("vote") or {}).get("agree")
        conf = (calibrate_vote("point_class", float(out["confidence"]), res.model, agree, "mapper") if voting
                and agree is not None else calibrate_model("point_class", float(out["confidence"]), res.model, "mapper"))
        return LLMAnswer(out["class"], conf, json.dumps(out), res.cost_usd, res.latency_s, res.model)


def get_provider(name: str, km=None) -> LLMProvider:
    if name == "none":
        return NoLLM()
    if name in ("vertex", "point_class"):
        return JobClassifier(km)
    if name in ("opus", "argon", "hydrogen") or name.startswith("vote"):
        return JobClassifier(km, model=name)
    raise ValueError(f"unknown LLM provider {name!r}; use none, vertex, opus, argon, hydrogen or vote")
