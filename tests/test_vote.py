"""Q1 (plan-delivery §6.8): two models vote, the setup's context rules, wider candidate lists, the accuracy page.
Every model here is scripted: nothing leaves the machine."""
import json

import pytest

from projectmodel import calibration as cal
from projectmodel.ai import ModelError, Router, Scripted, jobs
from projectmodel.ai.config import AIConfig
from projectmodel.db.store import Store
from projectmodel.intake import point_ai
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.llm import widen
from projectmodel.scoring import accuracy

READY = AIConfig(project="test-project")
CANDS = ["Damper_Command", "Damper_Position_Command", "Command"]
VALUES = {"name": "DPR-O · Damper Output", "path": "VAV-01", "equipment_class": "VAV",
          "candidates": "\n".join(f"- {c}" for c in CANDS), "candidate_list": CANDS}


def ans(cls, conf):
    return json.dumps({"class": cls, "confidence": conf, "why": f"it is {cls}"})


def two_families(claude, gemini):
    return Router(READY, providers={"claude": Scripted(claude), "gemini": Scripted(gemini)})


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


# the vote ----------------------------------------------------------------------------------------------------------

def test_pick_pair_takes_one_model_per_family_and_skips_models_that_are_off():
    r = Router(READY, providers={"claude": Scripted([]), "gemini": Scripted([])})
    assert r.pick_pair(["opus", "argon", "hydrogen"]) == ["opus", "argon"]
    r.not_enabled.update({"opus": "404"})
    assert r.pick_pair(["opus", "argon", "hydrogen"]) == ["argon", "hydrogen"]  # one family: two of it
    only_gemini = Router(READY, providers={"gemini": Scripted([])})  # a test router calls only its own providers
    assert only_gemini.pick_pair(["opus", "argon"]) == ["argon"]


def test_agreement_raises_confidence_and_every_call_is_logged():
    store = Store(":memory:")
    r = two_families([ans("Damper_Position_Command", 0.8)], [ans("Damper_Position_Command", 0.7)])
    res = jobs.run_vote("point_class", VALUES, models=["opus", "argon"], router=r, store=store, project="t")
    out = res.output
    assert out["class"] == "Damper_Position_Command" and out["vote"]["agree"] is True
    assert out["confidence"] == pytest.approx(1 - 0.2 * 0.3) and out["confidence"] > 0.8
    assert res.model == "vote:opus+argon" and len(res.attempts) == 2
    assert store.conn.execute("SELECT COUNT(*) FROM llm_calls WHERE job = 'point_class'").fetchone()[0] == 2


def test_a_split_goes_to_review():
    r = two_families([ans("Damper_Position_Command", 0.95)], [ans("Damper_Command", 0.9)])
    out = jobs.run_vote("point_class", VALUES, models=["opus", "argon"], router=r).output
    assert out["vote"]["agree"] is False and out["class"] == "Damper_Position_Command"  # the more confident one
    assert out["confidence"] == jobs.SPLIT_CAP < point_ai.AUTO_ACCEPT
    assert out["vote"]["answers"] == {"opus": "Damper_Position_Command", "argon": "Damper_Command"}


def test_one_voter_failing_leaves_the_other_answer_and_both_failing_raises():
    r = two_families([ModelError("boom")], [ans("Damper_Command", 0.7)])
    out = jobs.run_vote("point_class", VALUES, models=["opus", "argon"], router=r).output
    assert out["class"] == "Damper_Command" and out["vote"]["agree"] is None and out["confidence"] == 0.7
    r = two_families([ModelError("boom")], [ModelError("bang")])
    with pytest.raises(ModelError, match="both voters failed"):
        jobs.run_vote("point_class", VALUES, models=["opus", "argon"], router=r)


def test_jobs_with_more_than_one_id_have_no_vote():
    with pytest.raises(ModelError, match="no vote"):
        jobs.run_vote("plan_meaning", {}, router=two_families([], []))


def test_vote_strata_keep_agreement_and_splits_apart():
    assert cal.vote_keys("vote:argon+hydrogen", True, "intake") == ("vote:argon+hydrogen:agree|intake",
                                                                    "vote:argon+hydrogen:agree")
    assert cal.vote_keys("vote:argon+hydrogen", False)[0].endswith(":split")
    items = ([{"raw": 0.99, "ok": True, "keys": cal.vote_keys("v", True)}] * 30
             + [{"raw": 0.5, "ok": False, "keys": cal.vote_keys("v", False)}] * 30)
    c = cal.fit("point_class", items)
    assert c.apply(0.99, cal.vote_keys("v", True)) == 1.0 and c.apply(0.5, cal.vote_keys("v", False)) == 0.0


def test_setup_applies_a_vote_and_agreement_may_pass_the_single_model_cap(monkeypatch):
    monkeypatch.setenv("PM_AI_VOTE", "on")
    monkeypatch.setattr(point_ai, "calibrate_vote", lambda job, raw, model, agree, caller: 0.97 if agree else 0.4)
    facts = [{"id": "ctrl:VAV-01", "kind": "controller", "label": "VAV-01", "method": "parsed", "conf": 0.95,
              "data": {"device": "VAV-01", "equip": "VAV01"}, "src": {}, "step": "submittal", "ask": None},
             {"id": "pt:x", "kind": "point", "label": "VAV-01.X", "method": "rule", "conf": 0.6, "step": "submittal",
              "ask": None, "src": {}, "data": {"ref": "NAE/FC-1.VAV-01.X", "device": "VAV-01", "short": "X",
                                               "description": "Mystery Value", "io": "AV", "units": "",
                                               "class": "Command"}}]
    eq = [{"data": {"normal": "VAV01", "class": "VAV"}}]
    r = two_families([ans("Command", 0.9)], [ans("Command", 0.9)])
    point_ai.refine(facts, eq, lambda m: None, project="t", cache={}, router=r, store=Store(":memory:"))
    f = facts[1]
    assert f["data"]["ai"]["vote"]["agree"] is True and f["data"]["ai"]["model"].startswith("vote:")
    assert f["conf"] == 0.97 > point_ai.AI_CAP  # the vote's calibration decides, up to VOTE_CAP


# context rules -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("cls, desc, io, eq, want", [
    ("Damper_Command", "Damper Output", "AO", "VAV", "Damper_Position_Command"),   # an analog output sets a position
    ("Damper_Command", "Damper Output", "BO", "VAV", "Damper_Command"),            # a binary one does not
    ("Supply_Air_Flow_Sensor", "Supply Airflow", "AI", "VAV", "Discharge_Air_Flow_Sensor"),  # terminal unit
    ("Supply_Air_Flow_Sensor", "Supply Airflow", "AI", "AHU", "Supply_Air_Flow_Sensor"),     # not on an AHU
    ("Air_Flow_Setpoint", "Airflow Setpoint", "AV", "VAV", "Discharge_Air_Flow_Setpoint"),   # the template's slot
    ("Speed_Sensor", "Supply Fan Wall Speed (VFD)", "AO", "AHU", "Fan_Speed_Command"),      # an output commands
    ("Speed_Sensor", "VFD Fault", "BI", None, "Fault_Status"),                               # a binary input: status
])
def test_context_rules(cls, desc, io, eq, want):
    assert point_ai.context_class(cls, desc, io, eq)[0] == want


def test_context_rules_leave_a_bare_function_alone_and_a_persons_term_untouched():
    assert point_ai.context_class("Status", "Duct Smoke Detector", "BI", "AHU")[0] == "Status"
    f = {"id": "pt:t", "kind": "point", "method": "rule", "conf": 0.95, "data": {
        "description": "Damper Output", "io": "AO", "class": "Damper_Command", "device": "", "term": True}}
    assert point_ai.apply_context([f], []) == 0 and f["data"]["class"] == "Damper_Command"


def test_occupancy_reads_as_occupied():
    from projectmodel.intake.submittal import classify
    assert classify("Occupancy Command", "OCC")[0] == "Occupancy_Command"


# candidate lists ---------------------------------------------------------------------------------------------------

def test_widen_reaches_what_the_name_cannot(km):
    vav = km.templates["vav"]
    out = widen(km, ["Occupancy_Status", "Status"], vav)
    assert out[:2] == ["Occupancy_Status", "Status"] and "Occupancy_Command" in out  # the template's slot
    out = widen(km, ["Damper_Position_Command"])
    assert "Damper_Command" in out and "Damper_Position_Sensor" in out  # the parent, the other function
    assert all(c in km.classes for c in widen(km, ["Not_A_Class", "Fan_Status"], vav, ("Status",)))
    assert len(widen(km, ["Status"], vav, ("Status", "Command"), limit=4)) == 4


# the accuracy page -------------------------------------------------------------------------------------------------

def _system(model, exact, auto_right, narrower=0):
    return {"label": f"alpha/names_paths · rules + {model}", "kind": "system", "set": "alpha/names_paths",
            "model": model, "n": 100, "exact_pct": exact, "right_or_broader_pct": exact, "rules_alone_exact_pct": 80,
            "asked": 10, "auto": {"threshold": 0.9, "n": 60, "pct": 60.0, "right_pct": auto_right, "wrong": 1},
            "review": 40, "wrong": 100 - exact, "wrong_narrower_than_key": narrower,
            "exact_or_narrower_pct": exact + narrower, "top_wrong": [["Occupied status", "A", "B", 12]]}


def test_accuracy_page_picks_the_best_safe_row_and_says_why_below_the_floor(tmp_path):
    (tmp_path / "point_class.json").write_text(json.dumps({
        "rows": [_system("argon", 84, 99.0, narrower=9), _system("vote:argon+hydrogen", 88, 96.0)],
        "skipped": [{"model": "opus", "why": "404"}]}))
    (tmp_path / "learning.json").write_text(json.dumps({"sets": ["alpha/names_paths"], "runs": [{
        "project": "alpha/names_paths", "fixed_points": 34, "overall": {
            "before": {"pct": 85.3}, "after": {"pct": 97.3}, "above_threshold_after": {"n": 1595, "pct": 98.8}}}]}))
    page = accuracy.build(tmp_path, not_enabled={"opus": "404"})
    alpha = next(j for j in page["jobs"] if j["job"] == "point_class:alpha/names_paths")
    assert alpha["best"].endswith("argon")  # the vote is better but its auto band is under 98%
    assert alpha["machine_pct"] == 84 and not alpha["meets_floor"] and alpha["status"] == "below"
    assert any("9 of the 16" in w for w in alpha["why"]) and any("Occupied status" in w for w in alpha["why"])
    assert any("Claude" in c for c in alpha["closes"])
    learn = next(j for j in page["jobs"] if j["job"] == "learning")
    assert learn["status"] == "ok" and learn["why"] == []
    assert page["blockers"] and page["blockers"][0]["models"] == ["opus"]
    lines = []
    accuracy.print_page(page, lines.append)
    assert any("BLOCKER" in ln for ln in lines) and any("<- below" in ln for ln in lines)
    assert json.loads(accuracy.write(page, tmp_path).read_text())["summary"]["jobs"] == 2


# Claude where the organization policy forbids structured outputs -------------------------------------------------

def test_claude_asks_for_the_schema_in_the_prompt_when_structured_outputs_are_refused():
    from projectmodel.ai.calls import parse_json
    from projectmodel.ai.models import MODELS
    from projectmodel.ai.providers import ModelRequest, ModelResponse, VertexClaude, structured_outputs_refused

    refusal = ("Claude Opus 5.5: HTTP 400: Organization Policy constraint constraints/vertexai."
               "allowedPartnerModelFeatures violated ... disallowed feature structured_outputs for Partner model")
    assert structured_outputs_refused(refusal) and not structured_outputs_refused("HTTP 400: bad request")
    p = VertexClaude(READY, client=object())
    sent = []

    def fake(model, req, on_text=None):
        sent.append(p.schema_in_prompt)
        if not p.schema_in_prompt:
            raise ModelError(refusal)
        return ModelResponse(text='Here: {"class": "Command"}', content=[], tool_calls=[], stop_reason="end_turn")

    p._complete = fake
    req = ModelRequest(system="s", messages=[{"role": "user", "content": "x"}], json_schema={"type": "object"})
    assert p.complete(MODELS["opus"], req).text.endswith("}") and sent == [False, True]
    p.complete(MODELS["opus"], req)
    assert sent == [False, True, True]  # learnt once: no second refused call
    assert parse_json('Here: {"class": "Command"}') == {"class": "Command"}
    with pytest.raises(ModelError):
        p.schema_in_prompt = False
        p._complete = lambda m, r, on_text=None: (_ for _ in ()).throw(ModelError("HTTP 400: other"))
        p.complete(MODELS["opus"], req)


def test_accuracy_page_compares_opus_with_gemini_and_with_the_page_before(tmp_path):
    rows = [_system("argon", 90, 98.5), _system("opus", 92, 98.6), _system("vote:opus+argon", 90.5, 99.0)]
    for r in rows:
        r["set"], r["label"] = "troop_d", f"troop_d · rules + {r['model']}"
    (tmp_path / "point_class.json").write_text(json.dumps({"rows": [
        *rows, {"kind": "model", "set": "troop_d", "model": "opus", "label": "troop_d · opus",
                "cost": {"usd": 0.25}}], "skipped": []}))
    (tmp_path / "accuracy_before_opus.json").write_text(json.dumps({"date": "2026-11-28", "jobs": [
        {"job": "point_class:troop_d", "machine_pct": 88.0, "best": "argon",
         "auto": {"n": 50, "share_pct": 50.0, "right_pct": 98.0}}]}))
    page = accuracy.build(tmp_path)
    j = page["jobs"][0]
    assert j["before_opus"]["change_pts"] == 4.0 and j["before_opus"]["auto"]["n"] == 50
    assert j["opus"]["switch"] and j["opus"]["opus_best"] == "opus" and page["switch_to_opus"] == [j["job"]]
    assert page["cost_per_building"]["per_job"]["point_class:troop_d"] == {"opus": 0.25}
    assert page["baseline"] == "2026-11-28" and not page["blockers"]
