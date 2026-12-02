"""UX review batch 3 (docs/ux-review.md): a review decision can be taken back (F8), an example started before is
offered to continue instead of copied again (F4)."""
from pathlib import Path

import pytest

from projectmodel import review
from projectmodel.adapters.haystack import read_blind_export
from projectmodel.db.store import Store
from projectmodel.knowledge_model import shared_knowledge_model
from projectmodel.mapper.pipeline import Mapper

ROOT = Path(__file__).resolve().parents[1]
P = "alpha/names_paths"
COLS = ("class", "method", "confidence", "status", "source", "source_file", "source_ref", "confirmed_by")


@pytest.fixture(scope="module")
def mapped():
    store = Store(":memory:")
    Mapper(shared_knowledge_model()).run(read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), store, P)
    return store


def _row(store, nid):
    r = store.conn.execute("SELECT * FROM nodes WHERE project = ? AND id = ?", (P, nid)).fetchone()
    return {k: r[k] for k in COLS}


def _edge(store, key):
    r = store.conn.execute("SELECT * FROM edges WHERE project = ? AND src = ? AND rel = ? AND dst = ?",
                           (P, *key)).fetchone()
    return {k: r[k] for k in COLS[1:]}


def test_undo_puts_accepted_fixed_and_rejected_rows_back_as_proposed(mapped):
    s, km = mapped, shared_knowledge_model()
    waiting = [i for i in review.queue(s, P) if i["target"] == "node"][:3]
    ids = [i["id"] for i in waiting]
    before = {i: _row(s, i) for i in ids}
    review.accept(s, P, ids[:1], "ana")
    review.fix_class(s, km, P, ids[1:2], "Zone_Air_Temperature_Sensor", "ana")
    review.reject(s, P, ids[2:], "ana")
    assert {_row(s, i)["method"] for i in ids} == {"human"}
    assert review.undo(s, P, ids, "ana") == 3
    assert {i: _row(s, i) for i in ids} == before          # exactly what the machine had proposed
    assert set(ids) <= {i["id"] for i in review.queue(s, P)}
    assert review.undo(s, P, ids, "ana") == 0              # nothing left to take back


def test_undo_takes_back_a_link(mapped):
    s = mapped
    edge = next(i for i in review.queue(s, P) if i["target"] == "edge")
    key = (edge["src"], edge["rel"], edge["dst"])
    before = _edge(s, key)
    review.accept_edges(s, P, [key], "ana")
    assert _edge(s, key)["status"] == "confirmed"
    assert review.undo(s, P, ["|".join(key)], "ana") == 1 and _edge(s, key) == before


def test_the_setup_list_says_how_far_each_building_got(tmp_path, monkeypatch):
    from projectmodel.api import setup as api
    from projectmodel.intake import state
    monkeypatch.setattr(state, "INTAKE_DIR", tmp_path)
    a = state.Intake.create("MSU Molecular Bioscience Building", example="msu_mbb", root=tmp_path)
    state.Intake.create("MSU Molecular Bioscience Building", example="msu_mbb", root=tmp_path)
    a.s["facts"]["plans"] = {}
    a.save()
    got = {b["slug"]: b for b in api.index()["buildings"]}
    assert got[a.slug]["steps_read"] == 1 and got[a.slug]["steps_total"] == 5 and got[a.slug]["example"] == "msu_mbb"
    assert len(got) == 2 and not any(b["published"] for b in got.values())
