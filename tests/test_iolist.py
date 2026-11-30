"""D3, the point schedule and I/O plan (src/projectmodel/iolist/): offline, PM_AI=off.

Troop D's documents are read once (test_packages/troop_d) with the setup's rule readers; the models' answers come
from reports/iolist/troop_d_model_answers.json (the Opus + Argon vote, saved when it ran), so the done-when is checked
without a model call: recall and precision per unit type >= 85% against the submittal's point list, and the
controller count within 10% of the riser's.
"""
import io
import json
import xml.etree.ElementTree as ET
import zipfile

import pytest
from fastapi.testclient import TestClient

from projectmodel import curator, journal
from projectmodel.db import blobs
from projectmodel.db.store import Store
from projectmodel.iolist import ai, estimate, kb as kbmod, outputs, plan, project, rules, score
from projectmodel.iolist.inputs import Unit, from_package, norm
from projectmodel.knowledge_model import load_knowledge_model

P = "troop_d/documents"


@pytest.fixture(scope="module")
def inp():
    return from_package(project.TEST_PACKAGES["troop_d"], project.AS_BUILT_STEPS)


@pytest.fixture(scope="module")
def key():
    return score.load_key("troop_d")


@pytest.fixture(scope="module")
def est(inp):
    return estimate.estimate(inp, ai=project.saved_answers_fill("troop_d"))


@pytest.fixture()
def tmp_blobs(tmp_path, monkeypatch, inp):
    monkeypatch.setattr(blobs, "get_blobs", lambda: blobs.LocalBlobs(tmp_path))
    monkeypatch.setattr(rules, "_dev_inputs", lambda: inp)
    monkeypatch.setenv("PM_KNOWLEDGE_DIR", str(tmp_path / "knowledge"))
    return tmp_path


@pytest.fixture()
def st():
    s = Store(":memory:")
    journal.ensure_schema(s)
    journal.set_consent(s, "ana@example.com", True)
    return s


def test_knowledge_loads():
    kb = kbmod.load()
    assert {"vav", "fvav", "ahu", "chiller", "pump", "system", "ef", "split"} <= set(kb.families)
    assert kb.profile_ids[:3] == ["jci-metasys", "tridium-jace", "honeywell-optimizer"]
    assert kb.controllers["jci-fac4911"].io == {"ui": 10, "di": 6, "triac": 4, "ao": 4, "co": 4}


def test_held_out_refused():
    with pytest.raises(ValueError):
        score.load_key("liberty_boe")


def test_norm():
    assert norm("VAV-01") == norm("VAV1") == "VAV1"
    assert norm("AHU-1") == norm("AHU01")


def test_estimate_meets_done_when(est, key):
    """Recall and precision >= 85% for every unit type, and the controller count within 10% of the riser's."""
    pl = plan.assign(est["rows"], est["units"], docs_text=" ".join(u["note"] for u in est["units"]) + " metasys")
    s = score.score(est["rows"], key, pl)
    assert s["all_types_meet_floor"], {k: (v["recall_pct"], v["precision_pct"]) for k, v in s["per_unit_type"].items()}
    assert s["points"]["recall_pct"] >= 99 and s["points"]["precision_pct"] >= 99
    assert s["controllers"]["within_10_pct"], s["controllers"]
    assert s["controllers"]["riser"] == 65
    # every row is traceable: source, method, confidence, status, evidence
    for r in est["rows"]:
        assert r["source"] in kbmod.SOURCES and r["method"] in ("rule", "parsed", "llm", "human")
        assert 0 <= r["confidence"] <= 1 and r["status"] in ("confirmed", "proposed", "suggested")
        assert r["evidence"], r


def test_rules_only(inp, key):
    s = score.score(estimate.estimate(inp)["rows"], key)
    assert s["points"]["precision_pct"] >= 99
    assert s["points"]["recall_pct"] >= 95
    assert s["per_unit_type"]["vav"]["recall_pct"] == 100


def test_vote_makes_suggestions():
    """Points both models give are proposals; what one alone asks for, or a class a rule row already has, waits."""
    g = {"units": [Unit("AHU-1", "ahu", "AHU")],
         "rows": [{"key": "sf-s", "name": "SF-S", "label": "Supply fan status", "brick_class": "Fan_Status",
                   "io": "BI", "units": "", "evidence": [{"source": "diagram", "ref": "M-303", "text": "(9) STATUS"}]}]}
    answers = {
        "opus": {"counts": [{"row": "R1", "count": 9, "why": "(9) STATUS", "confidence": 0.9}],
                 "add": [{"class": "Supply_Air_Flow_Sensor", "io": "AI", "count": 1, "label": "Airflow", "why": "x",
                          "confidence": 0.8},
                         {"class": "Fan_Status", "io": "BI", "count": 1, "label": "dup", "why": "x", "confidence": .9}]},
        "argon": {"counts": [{"row": "R1", "count": 6, "why": "(6)", "confidence": 0.7}],
                  "add": [{"class": "Supply_Air_Flow_Sensor", "io": "AI", "count": 1, "label": "Airflow station",
                           "why": "y", "confidence": 0.7}]}}
    rows = ai.apply(ai.combine(answers, ["opus", "argon"]), g, vote=True)
    fan = [r for r in rows if r["brick_class"] == "Fan_Status" and r["key"] == "sf-s"]
    assert len(fan) == 8                                       # instances 2..9
    assert sum(r["status"] == "suggested" for r in fan) == 3   # 7..9: only Opus
    assert all(r["confidence"] <= ai.AI_CAP for r in rows)
    flow = [r for r in rows if r["brick_class"] == "Supply_Air_Flow_Sensor"]
    assert len(flow) == 1 and flow[0]["status"] != "suggested" and flow[0]["vote"] == "both models"
    dup = [r for r in rows if r["key"].startswith("m-fan")]
    assert dup and all(r["status"] == "suggested" for r in dup)
    # a model that failed agrees with nothing
    lone = ai.apply(ai.combine({"opus": answers["opus"]}, ["opus", "argon"]), g, vote=True)
    assert all(r["status"] == "suggested" for r in lone)


def test_plan_packs_modules_and_spare():
    kb = kbmod.default_kb()
    rows = [{"id": f"AHU1:p{i}:1", "unit": "AHU-1", "family": "ahu", "brick_class": "Temperature_Sensor", "io": "AI",
             "status": "proposed", "label": f"T{i}"} for i in range(30)]
    units = [{"tag": "AHU-1", "family": "ahu", "make": ""}]
    pl = plan.assign(rows, units, kb=kb, profile="jci-metasys")
    s = pl["summary"]
    assert s["controllers"] == {"ahu": 1} and s["modules"] >= 1 and s["network_devices"] == 1
    assert s["spare_by_type"]["AI"] == 3        # 10% of 30, rounded up
    assert all(r["controller"] and r["terminal"] for r in rows)
    terms = {(r["controller"], r["terminal"]) for r in rows}
    assert len(terms) == 30                    # no two points on one terminal


def test_plan_profile_switch_changes_the_order(est):
    a = plan.assign([dict(r) for r in est["rows"]], est["units"], profile="jci-metasys")
    b = plan.assign([dict(r) for r in est["rows"]], est["units"], profile="tridium-jace")
    assert a["summary"]["network_devices"] == 65
    assert {o["item"] for o in a["order"]} != {o["item"] for o in b["order"]}
    assert any(o["role"] == "field device" for o in b["order"])   # ECY: actuators and airflow ordered separately


def test_as_built(inp, key):
    from projectmodel.iolist.asbuilt import as_built
    ab = as_built(inp)
    assert len(ab["rows"]) == 847
    s = score.score(ab["rows"], key)
    assert s["points"]["recall_pct"] >= 95
    assert sum(any(e["source"] == "bms" for e in r["evidence"]) for r in ab["rows"]) >= 800


def test_edit_rules_apply_and_signature():
    row = {"family": "ahu", "brick_class": "Fan_Status", "io": "BI"}
    rule = rules.edit_rule("edit", row, "io", "NET")
    assert rule == {"area": "io_plan", "when": {"family": "ahu", "brick_class": "Fan_Status", "field": "io"},
                    "then": {"io": "NET"}}
    assert rules.edit_rule("edit", row, "controller", "X") is None      # not pattern-like
    rows = [{"id": "a", "unit": "AHU-1", "family": "ahu", "brick_class": "Fan_Status", "io": "BI", "status": "proposed",
             "confidence": 0.8, "method": "rule", "evidence": []},
            {"id": "b", "unit": "VAV-1", "family": "vav", "brick_class": "Fan_Status", "io": "BI",
             "status": "proposed", "confidence": 0.8, "method": "rule", "evidence": []}]
    out = rules.apply_rules(rows, [{**rule, "id": "r1", "scope": "global"}])
    assert out[0]["io"] == "NET" and out[0]["rules"] == ["global:r1"] and out[0]["status"] == "confirmed"
    assert out[1]["io"] == "BI"


def test_project_edits_journal_and_rule(tmp_blobs, st, inp):
    km = load_knowledge_model()
    doc = project.build(P, inputs=inp, use_ai=False)
    assert doc["plan"]["summary"]["network_devices"] == 65
    fans = [r for r in doc["rows"] if r["unit"] == "AHU01" and r["brick_class"] == "Fan_Status"]
    r1 = project.edit(P, fans[0]["id"], "units", "on/off", person="ana@example.com", store=st, km=km)
    row = next(r for r in r1["doc"]["rows"] if r["id"] == fans[0]["id"])
    assert row["method"] == "human" and row["revision"] == 1 and row["history"][-1]["new"] == "on/off"
    assert r1["asks"] == []
    r2 = project.edit(P, fans[1]["id"], "units", "on/off", person="ana@example.com", store=st, km=km)
    assert len(r2["asks"]) == 1                               # the same edit twice: "Save this as a rule?"
    ask = r2["asks"][0]
    keys = [c["key"] for c in ask["choices"]]
    assert "contractor" in keys and "everywhere" in keys and keys[-1] == "no"
    eps = journal.episodes(st, project=P)
    assert len(eps) == 2 and all(e["kind"] == "io_plan" and e["signature"] for e in eps)
    # saved for the contractor: the next build applies it to every AHU fan status
    curator.answer(st, km, ask["id"], "ana@example.com", "contractor")
    assert rules.load_rules(P, "Johnson Controls")
    doc = project.build(P, inputs=inp, use_ai=False)
    fans = [r for r in doc["rows"] if r["unit"] == "AHU01" and r["brick_class"] == "Fan_Status"]
    assert all(r["units"] == "on/off" for r in fans) and all(r["rules"] for r in fans)
    # edits survive a rebuild
    assert next(r for r in doc["rows"] if r["id"] == fans[0]["id"])["method"] == "human"


def test_project_bulk_add_delete_profile(tmp_blobs, st, inp):
    km = load_knowledge_model()
    project.build(P, inputs=inp, use_ai=False)
    r = project.accept(P, band="0.75 to 0.9", person="ana@example.com", store=st, km=km)
    assert r["changed"] > 0
    a = project.analytics(r["doc"])
    assert a["confirmed_by_person"] == r["changed"]
    assert {b["band"] for b in a["bands"]} == {b[2] for b in score.BANDS}
    assert a["score"]["points"]["recall_pct"] >= 99
    r = project.add(P, "EF-CONT", {"brick_class": "Run_Status", "io": "BI", "label": "Run status"},
                    person="ana@example.com", store=st, km=km)
    new = [x for x in r["doc"]["rows"] if x["source"] == "human"]
    assert len(new) == 1 and new[0]["method"] == "human" and new[0]["status"] == "confirmed"
    r = project.delete(P, [new[0]["id"]], person="ana@example.com", store=st, km=km)
    assert next(x for x in r["doc"]["rows"] if x["id"] == new[0]["id"])["status"] == "rejected"
    r = project.set_profile(P, "honeywell-optimizer", person="ana@example.com", store=st, km=km)
    assert r["before"]["profile"] == "jci-metasys" and r["after"]["profile"] == "honeywell-optimizer"
    with pytest.raises(project.IOListError):
        project.edit(P, "nope", "io", "AI", person="ana@example.com")
    with pytest.raises(project.IOListError):
        project.edit(P, new[0]["id"], "io", "XX", person="ana@example.com")


def test_dev_check(tmp_blobs):
    ok = rules.dev_check({"area": "io_plan", "when": {"family": "ahu", "brick_class": "Fan_Status", "field": "units"},
                          "then": {"units": "on/off"}})
    assert ok["measured"] and ok["ok"], ok
    bad = rules.dev_check({"area": "io_plan", "when": {"family": "vav", "brick_class": "Zone_Air_Temperature_Sensor"},
                           "then": {"delete": True}})
    assert not bad["ok"] and "vav recall" in bad["why"]


def test_outputs(tmp_blobs, inp):
    doc = project.build(P, inputs=inp, use_ai=False)
    files = outputs.outputs(P)
    assert [f["output"] for f in files] == list(outputs.FILES)
    assert all(f["unconfirmed"] >= 0 for f in files)
    assert files[0]["unconfirmed"] == sum(r["status"] == "proposed" for r in doc["rows"])
    _, data, _ = outputs.render(doc, "schedule_csv")
    assert data.decode("utf-8-sig").splitlines()[0].startswith("Unit,Controller,Terminal,Point")
    _, data, _ = outputs.render(doc, "schedule_xlsx")
    z = zipfile.ZipFile(io.BytesIO(data))
    for n in z.namelist():
        if n.endswith((".xml", ".rels")):
            ET.fromstring(z.read(n))
    assert "xl/worksheets/sheet3.xml" in z.namelist()
    _, data, _ = outputs.render(doc, "schedule_pdf")
    assert data[:4] == b"%PDF"
    summary = json.loads(outputs.render(doc, "summary_json")[1])
    assert summary["network_devices"] == 65 and summary["points"] > 800


def test_api(tmp_blobs, inp, tmp_path, monkeypatch):
    from projectmodel.api.main import create_app
    monkeypatch.setattr(project, "inputs_for", lambda p, mode="estimate": inp)
    db = tmp_path / "kg.sqlite"
    Store(db).conn.close()
    app = create_app(db, seed=False, serve_web=False)
    base = f"/api/projects/{P}/iolist"
    with TestClient(app) as c:
        assert c.get(base).json()["doc"] is None
        r = c.post(f"{base}/build", json={"use_ai": False}).json()
        assert r["doc"]["plan"]["summary"]["network_devices"] == 65 and r["analytics"]["rows"] > 800
        rid = next(x["id"] for x in r["doc"]["rows"] if x["status"] == "proposed")
        r = c.post(f"{base}/edit", json={"id": rid, "field": "label", "value": "Renamed"}).json()
        row = next(x for x in r["doc"]["rows"] if x["id"] == rid)
        assert row["method"] == "human" and row["label"] == "Renamed"
        r = c.post(f"{base}/profile", json={"profile": "tridium-jace"}).json()
        assert r["after"]["profile"] == "tridium-jace"
        assert c.post(f"{base}/edit", json={"id": rid, "field": "io", "value": "XX"}).status_code == 422
        d = c.get(f"{base}/download/schedule_csv")
        assert d.status_code == 200 and b"Unit,Controller" in d.content
        assert c.get("/api/memory/asks").status_code == 200
