"""Model cost per building (costs.py): the numbers are the sums of `llm_calls`, split per step, job and model."""

import json

import pytest
from streamlit.testing.v1 import AppTest

from projectmodel import costs
from projectmodel.ai import Router, Scripted, run_job
from projectmodel.ai.config import AIConfig
from projectmodel.db.store import Node, Store

TROOP = "troop-d-crime-lab"


def log(store, project, job, cost, seconds=1.0, model="gemini-4-argon", ok=True, tokens=(100, 20, 0)):
    return store.log_llm_call(project, 0, "scripted", model, "{}", "{}", cost, seconds, job=job, prompt=f"{job}@1",
                              input_tokens=tokens[0], output_tokens=tokens[1], cached_tokens=tokens[2], ok=ok)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "kg.sqlite")
    log(s, f"intake:{TROOP}", "plan_meaning", 0.12, 40.0, "claude-opus-5-5")
    log(s, f"intake:{TROOP}", "plan_meaning", 0.09, 30.0, "claude-opus-5-5")
    log(s, f"intake:{TROOP}", "sequence_read", 0.30, 20.0, "gemini-4-hydrogen")
    log(s, f"intake:{TROOP}:submittal", "point_class", 0.004, 1.5)
    log(s, f"intake:{TROOP}:submittal", "point_class", 0.003, 1.0)
    log(s, f"intake:{TROOP}:bms", "point_class", 0.002, 2.0)
    log(s, f"intake:{TROOP}:bms", "point_bind", 0.001, 0.5, ok=False)  # a failed call is a row, and it is counted
    log(s, f"intake:{TROOP}", "point_class", 0.005, 1.0)  # logged before the step was recorded
    log(s, f"{TROOP}/documents", "document_digest", 0.02, 3.0)
    log(s, f"{TROOP}/documents", "agent_chat", 0.05, 6.0, "gemini-4-hydrogen")
    log(s, "alpha/names_paths", "point_class", 0.5, 9.0)  # another building
    log(s, "", "agent_chat", 0.016, 2.0)                  # no building
    return s


def sql_total(store, where="1 = 1", args=()):
    return store.conn.execute(f"SELECT COUNT(*), SUM(cost_usd), SUM(latency_s) FROM llm_calls WHERE {where}",
                              args).fetchone()


def test_building_of_every_spelling():
    assert costs.building_of(f"{TROOP}/documents") == TROOP
    assert costs.building_of(f"intake:{TROOP}") == TROOP
    assert costs.building_of(f"intake:{TROOP}:bms") == TROOP
    assert costs.building_of(TROOP) == TROOP
    assert costs.building_of("") == costs.building_of(None) == ""


def test_troop_d_total_equals_the_sum_in_llm_calls(store):
    c = costs.building_cost(store, TROOP)
    n, usd, secs = sql_total(store, "project = ? OR project LIKE ? OR project LIKE ?",
                             (f"{TROOP}/documents", f"intake:{TROOP}%", f"{TROOP}/%"))
    assert (c.calls, c.failed) == (n, 1) == (10, 1)
    assert c.cost_usd == pytest.approx(usd) == pytest.approx(0.12 + 0.09 + 0.30 + 0.004 + 0.003 + 0.002 + 0.001
                                                             + 0.005 + 0.02 + 0.05)
    assert c.seconds == pytest.approx(secs)
    # the same building from any of its project ids
    assert costs.building_cost(store, f"{TROOP}/documents").cost_usd == pytest.approx(c.cost_usd)
    assert costs.building_cost(store, f"intake:{TROOP}:bms").cost_usd == pytest.approx(c.cost_usd)


def test_each_split_adds_up_to_the_total(store):
    c = costs.building_cost(store, TROOP)
    for split in (c.by_step, c.by_job, c.by_model):
        assert sum(x.calls for x in split) == c.calls
        assert sum(x.cost_usd for x in split) == pytest.approx(c.cost_usd)
        assert sum(x.seconds for x in split) == pytest.approx(c.seconds)
        assert sum(x.input_tokens for x in split) == c.input_tokens == 10 * 100


def test_per_step_cost_matches_the_log(store):
    c = costs.building_cost(store, TROOP)
    by = {s.key: s for s in c.by_step}
    assert by["plans"].cost_usd == pytest.approx(0.21) and by["plans"].calls == 2
    assert by["sequences"].cost_usd == pytest.approx(0.30)
    assert by["submittal"].cost_usd == pytest.approx(0.007)  # the step's own point classes, from the project id
    assert by["bms"].cost_usd == pytest.approx(0.003) and by["bms"].failed == 1
    assert by["setup"].cost_usd == pytest.approx(0.005)      # a point class with no step recorded
    assert by["knowledge"].cost_usd == pytest.approx(0.02)
    assert by["agent"].cost_usd == pytest.approx(0.05)
    assert [s.key for s in c.by_step] == [k for k in costs.STEP_ORDER if k in by]  # in the order of the setup
    assert c.step("schedules").calls == 0  # a step with no model call is a zero line, not a missing one


def test_per_job_and_per_model(store):
    c = costs.building_cost(store, TROOP)
    assert [j.key for j in c.by_job][:2] == ["sequence_read", "plan_meaning"]  # dearest first
    assert {m.key: m.calls for m in c.by_model}["claude-opus-5-5"] == 2


def test_cost_per_1000_points(store):
    c = costs.building_cost(store, TROOP, points=847)
    assert c.per_1000_points == pytest.approx(c.cost_usd / 847 * 1000, abs=1e-4)
    assert costs.building_cost(store, TROOP).per_1000_points is None  # no graph yet, no count
    node = lambda i: Node(f"p{i}", "point", f"P{i}", None, "f", "r", "parsed", 1.0)  # noqa: E731
    store.write_source(f"{TROOP}/documents", "src", 1, [node(i) for i in range(4)], [], [])
    c = costs.building_cost(store, TROOP)
    assert c.points == 4
    assert c.per_1000_points == pytest.approx(c.cost_usd / 4 * 1000, abs=1e-4)
    assert costs.all_costs(store)[TROOP].points == 4


def test_all_costs_equals_the_log(store):
    every = costs.all_costs(store)
    n, usd, secs = sql_total(store)
    assert sum(c.calls for c in every.values()) == n
    assert sum(c.cost_usd for c in every.values()) == pytest.approx(usd)
    assert every[TROOP].cost_usd == pytest.approx(costs.building_cost(store, TROOP).cost_usd)
    assert every["alpha"].cost_usd == pytest.approx(0.5)
    assert every[""].calls == 1  # calls that belong to no building are kept apart, not lost


def test_a_building_without_calls_is_zero(store):
    c = costs.building_cost(store, "nowhere")
    assert (c.calls, c.cost_usd, c.seconds, c.by_step, c.summary) == (0, 0, 0, [], "no model calls")


def test_answer_cost_is_the_sum_of_its_calls(store):
    ids = [r[0] for r in store.conn.execute("SELECT id FROM llm_calls WHERE job = 'agent_chat' ORDER BY id")]
    line = costs.calls_cost(store, ids)
    assert line.calls == 2 and line.cost_usd == pytest.approx(0.066) and line.seconds == pytest.approx(8.0)
    assert costs.calls_cost(store, []).calls == 0


def test_real_calls_through_the_router_are_counted(tmp_path):
    """The path a setup takes: Router.call prices and logs the call, costs.py reads it back."""
    store = Store(tmp_path / "kg.sqlite")
    ok = json.dumps({"class": "Zone_Air_Temperature_Sensor", "confidence": 0.9, "why": "ZN-T"})
    router = Router(AIConfig(project="test-project"), providers={"gemini": Scripted([ok, ok, ok])})
    values = {"name": "ZN-T", "path": "VAV-2-14", "equipment_class": "VAV", "candidate_list":
              ["Zone_Air_Temperature_Sensor"], "candidates": "- Zone_Air_Temperature_Sensor"}
    for _ in range(3):
        run_job("point_class", values, router=router, store=store, project=f"intake:{TROOP}:submittal")
    c = costs.building_cost(store, TROOP)
    n, usd, _ = sql_total(store)
    assert c.calls == n == 3 and c.cost_usd == pytest.approx(usd) and c.cost_usd > 0
    assert c.step("submittal").calls == 3


def test_the_setup_tells_the_step_of_its_point_classes(monkeypatch, tmp_path):
    """steps.run logs point classes under intake:<slug>:<step>, so costs.py can split submittal from BMS."""
    from projectmodel.intake import steps
    from projectmodel.intake.state import Intake
    if not steps.TEST_PACKAGE.exists():
        pytest.skip("test package missing: run scripts/build_troop_d.py")
    seen = []
    monkeypatch.setattr(steps.point_ai, "refine", lambda facts, equip, say, *, project, **kw: seen.append(project))
    it = Intake.create("Troop D test", root=tmp_path)
    for sid in ("plans", "schedules", "submittal"):
        f = steps.TEST_PACKAGE / steps.BY_ID[sid].test_file
        it.add_file(sid, f.name, f.read_bytes())
        steps.run(it, sid, lambda m: None)
    assert seen == [f"intake:{it.slug}:submittal"]
    assert costs.building_of(seen[0]) == it.slug


def test_formats():
    assert costs.fmt_cost(0.31) == "$0.31" and costs.fmt_cost(0.0042) == "$0.0042" and costs.fmt_cost(0) == "$0.00"
    assert costs.fmt_cost(1234.5) == "$1,234.50"
    assert [costs.fmt_time(s) for s in (0, 0.4, 5, 59.6, 120, 125, 135, 3700)] == [
        "0 s", "under 1 s", "5 s", "1 min", "2 min", "2 min", "2 min 15 s", "1 h 1 min"]
    assert costs.summary(41, 0.31, 120) == "41 calls, $0.31, 2 min"
    assert costs.summary(1, 0.0042, 3) == "1 call, $0.0042, 3 s"
    assert costs.summary(0, 0, 0) == "no model calls"


def test_as_dict_is_json_ready(store):
    d = costs.building_cost(store, TROOP, points=847).as_dict()
    json.dumps(d)
    assert d["building"] == TROOP and d["calls"] == 10 and d["per_1000_points"] > 0
    assert {"key", "label", "calls", "cost_usd", "seconds"} <= set(d["by_step"][0])


def test_the_breakdown_draws_the_same_numbers(store):
    def page(db):
        from projectmodel.app.costs_ui import breakdown, step_line
        from projectmodel.costs import building_cost
        from projectmodel.db.store import Store
        s = Store(db)
        breakdown(building_cost(s, "troop-d-crime-lab", points=847))
        step_line(s, "troop-d-crime-lab", "plans", 1)

    at = AppTest.from_function(page, args=(store.path,), default_timeout=60)
    at.run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption)
    assert "**$0.60** in 10 model calls" in text  # 0.60 = the sum in llm_calls
    assert "2 calls, $0.21, 1 min" in text         # the plans step: 70 s of model time


def test_the_cost_tab_lists_every_call_of_the_building(store):
    """The Cost tab's call list (item 7): the building's calls, newest first, with their step; they add up to the
    building's total, and a failed call is in it and marked."""
    calls = costs.calls_of(store, f"{TROOP}/documents")
    c = costs.building_cost(store, TROOP)
    assert len(calls) == c.calls == 10
    assert sum(x["cost_usd"] for x in calls) == pytest.approx(c.cost_usd)
    assert [x["id"] for x in calls] == sorted((x["id"] for x in calls), reverse=True)
    assert {x["step"] for x in calls} >= {"plans", "sequences", "submittal", "bms", "knowledge", "agent", "setup"}
    assert [x["job"] for x in calls if not x["ok"]] == ["point_bind"]
    assert all(costs.building_of(x["project"]) == TROOP for x in calls)
    assert len(costs.calls_of(store, TROOP, limit=3)) == 3


def test_the_calls_endpoint(store, tmp_path):
    from fastapi.testclient import TestClient

    from projectmodel.api.main import create_app
    r = TestClient(create_app(tmp_path / "kg.sqlite", seed=False)).get(f"/api/costs/{TROOP}/documents/calls",
                                                                       params={"limit": 4})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["building"] == TROOP and body["shown"] == 4 and body["calls"][0]["step_label"]
