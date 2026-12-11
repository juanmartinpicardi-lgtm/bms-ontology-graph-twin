"""Q1: every model job has a bake-off (scoring/model_jobs.py, job_cases.py). The keys load and name their sources,
each scorer gives full marks to an answer built from its key and none to a failed answer, every job of jobs.py has a
machine number on the accuracy page, and the held-out set is refused. No model calls."""
from __future__ import annotations

import json

import pytest

from projectmodel.ai.jobs import JOBS
from projectmodel.scoring import job_cases, model_jobs
from projectmodel.scoring.model_jobs import Case, Spec

SPECS = job_cases.specs()
# cases that need no git-ignored file and no simulation to build and score
CHEAP = ["bms_headers", "same_unit", "name_resolve", "equipment_variant", "memory_curator", "library_seek",
         "knowledge_extract", "schedule_layout", "submittal_read", "library_picture_check"]


def test_every_key_loads_and_names_its_sources():
    for job in SPECS:
        key = job_cases.load(job)
        assert key["job"] == job
        assert key["cases"], job
        assert "liberty" not in json.dumps(key["sets"]), job
        for c in key["cases"]:
            assert c.get("source"), (job, c.get("id"))


def _perfect(job: str, case: Case):
    k = case.key
    if job == "bms_headers":
        return {"columns": [{"field": f, "header": h, "confidence": 1.0} for f, h in k.items()]}
    if job in ("same_unit", "name_resolve"):
        return {"pick": k, "confidence": 1.0, "why": ""}
    if job == "equipment_variant":
        return {"options": [{"flag": f, "value": v} for f, v in k.items()], "confidence": 1.0, "why": ""}
    if job == "memory_curator":
        return {"choices": [{"candidate": cid, "option": f"{cid}.{r['accept'][0]}",
                             "title": f"These are {r['after']}", "why": ""} for cid, r in k.items()]}
    if job == "library_seek":
        return {"points": [{"object": p["object"], "name": p["name"], "class": p["class"], "confidence": 1.0}
                           for p in k]}
    if job == "knowledge_extract":
        return {"tags": [{"prefix": p, "class": cls[0]} for p, cls in k["tags"].items()],
                "terms": [{"phrase": g["names"][0], "class": g["classes"][0]} for g in k["terms"]], "notes": []}
    if job == "library_picture_check":
        return {"logo_or_text": k == "text", "text_seen": "", "shows_expected": k != "wrong", "single_object": True,
                "why": ""}
    if job in ("schedule_layout", "submittal_read"):
        return SPECS[job].rules(case)  # the rules read these dev pages whole (an upper bound, said on the page)
    raise KeyError(job)


@pytest.mark.parametrize("job", CHEAP)
def test_a_perfect_answer_scores_full_and_a_failed_one_none(job):
    spec = SPECS[job]
    for case in spec.cases():
        good = spec.score(_perfect(job, case), case)
        bad = spec.score(None, case)
        assert good and all(i["ok"] for i in good), (job, case.id, [i for i in good if not i["ok"]][:3])
        assert len(bad) >= 1 and not any(i["ok"] for i in bad), (job, case.id)


def test_wrong_answers_score_wrong():
    case = SPECS["name_resolve"].cases()[0]
    other = next(c for c in case.values["candidate_list"] if c != case.key)
    assert not job_cases.pick_score({"pick": other, "confidence": 0.9, "why": ""}, case)[0]["ok"]
    mc = SPECS["memory_curator"].cases()[0]
    cid, r = next((cid, r) for cid, r in mc.key.items() if len(r["options"]) > 1)
    worse = next(o for o in r["options"] if o not in r["accept"])
    items = job_cases.memory_curator_score({"choices": [{"candidate": cid, "option": f"{cid}.{worse}",
                                                         "title": "x", "why": ""}]}, mc)
    assert not next(i for i in items if i["what"].startswith(f"{cid} option"))["ok"]
    ke = SPECS["knowledge_extract"].cases()[0]
    items = job_cases.knowledge_extract_score({"tags": [{"prefix": "ZZQ", "class": "AHU"}], "terms": [],
                                               "notes": []}, ke)
    assert not next(i for i in items if i["what"] == "other tag ZZQ")["ok"]


def test_systest_scenario_items_without_a_simulation():
    spec = SPECS["systest_scenario"]
    cases = spec.cases()
    assert {c.key["system"] for c in cases} == {"ahu", "chw_plant", "vav"}  # Troop D has no hot water plant
    for c in cases:
        assert c.id not in c.values["existing"].split(", ")  # left out of the model's library
        assert c.values["_left_out"] == c.id
        assert len(spec.score(None, c)) == 2 + len(c.key["caught"])


def test_brick_equivalents_count_as_the_same_class():
    assert job_cases.same_class("Supply_Air_Temperature_Sensor", "Discharge_Air_Temperature_Sensor")
    assert job_cases.same_class("Discharge_Air_Flow_Setpoint", "Supply_Air_Flow_Setpoint")
    assert not job_cases.same_class("Air_Temperature_Sensor", "Discharge_Air_Temperature_Sensor")
    assert not job_cases.same_class(None, "Status")


def test_every_model_job_has_a_machine_number():
    page = json.loads((model_jobs.REPORTS / "accuracy.json").read_text())
    entries = {j["job"].split(":")[0]: j for j in page["jobs"]}
    alias = {"agent_chat": "agent", "agent_reason": "agent"}
    for job_id in JOBS:
        e = entries.get(alias.get(job_id, job_id))
        assert e is not None, job_id
        assert e["machine_pct"] is not None, job_id
        assert e["meets_floor"] or e["why"], job_id  # under the floor only with a reason


def test_model_job_reports_say_their_caveat_and_best_model():
    for job in SPECS:
        r = json.loads((model_jobs.REPORTS / f"{job}.json").read_text())
        assert r["shape"] == model_jobs.SHAPE and r["caveat"] and r["best"], job
        assert {x["model"] for x in r["rows"] if x["kind"] == "model"} == set(model_jobs.MODELS), job


def test_the_held_out_set_is_refused():
    spec = Spec("bms_headers", "t", "m", lambda: [Case("x", "liberty_boe", "s", {}, {})], lambda o, c: [])
    with pytest.raises(ValueError, match="held-out"):
        model_jobs.run(spec, ["hydrogen"])
