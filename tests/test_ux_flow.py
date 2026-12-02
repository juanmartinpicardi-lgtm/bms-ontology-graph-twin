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



def test_review_names_links_and_points_by_their_labels_not_their_ids(mapped):
    """ux-review C2, C4: a link reads "<name> feeds <name>", and a point says which equipment it is on."""
    assert review.rel_words("hasPoint") == "has point" and review.rel_words("feeds") == "feeds"
    items = review.queue(mapped, P)
    edge = next(i for i in items if i["target"] == "edge")
    assert edge["label"] == f"{edge['src_label']} {review.rel_words(edge['rel'])} {edge['dst_label']}"
    assert ":" not in edge["src_label"] and ":" not in edge["dst_label"]
    points = [i for i in items if i["target"] == "node" and i.get("equipment")]
    assert points and all(":" not in p["equipment"] for p in points)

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


class _Geocoder:
    """Knows only the town: the exact address finds nothing, as MSU's did (F9)."""
    name = "openstreetmap"

    def __init__(self):
        self.asked = []

    def search(self, q):
        from projectmodel.locate import Location
        self.asked.append(q)
        return [Location(q, 45.7, -111.0, "openstreetmap", "x", {}, "university", q)] if q.startswith("Montana") else []


def test_an_address_that_finds_nothing_falls_back_to_a_broader_search():
    from projectmodel.locate import search_broadening
    g = _Geocoder()
    q = "Molecular Bioscience Building, Montana State University, Bozeman, MT 59717, USA"
    places, used = search_broadening(g, q, "MSU Molecular Bioscience Building")
    assert used == "Montana State University, Bozeman, MT 59717, USA" and len(places) == 1
    assert g.asked == [q, "MSU Molecular Bioscience Building, Bozeman, MT 59717, USA", used]
    # a town is always left: never just a state or a country
    places, used = search_broadening(_Geocoder(), "Main St 1, Nowhere, ZZ 00000, USA")
    assert places == [] and used == "Main St 1, Nowhere, ZZ 00000, USA"


def test_plan_pages_are_asked_together_after_the_first_and_say_how_far_they_are(tmp_path, monkeypatch):
    """S10: the plan reader asked one page after another (2.5 min for Troop D). Now every page at once; and D4: each page answered is reported, so the step can show a bar and the time left."""
    import threading
    import time
    from pathlib import Path

    from projectmodel.db.store import Store
    from projectmodel.intake import pdfdoc, plan_ai
    from projectmodel.intake.steps import page_progress

    plans = Path(__file__).resolve().parents[1] / "test_packages/troop_d/1_floor_plans.pdf"
    pages = [p for p in range(pdfdoc.page_count(plans))][:4]
    spans = []

    def ask_page(values, img, router, store, project, model=None):
        t = time.perf_counter()
        time.sleep(0.4)
        spans.append((t, time.perf_counter(), threading.get_ident()))
        return {"output": {"kind": "floor_plan", "views": [], "rooms": [], "placements": []}, "model": "m",
                "cost_usd": 0.0, "calls": [{}]}

    monkeypatch.setattr(plan_ai, "ask_page", ask_page)
    monkeypatch.setattr(plan_ai, "checked", lambda a, pc: {"kind": "floor_plan", "floors": [], "rooms": [],
                                                           "placements": []})
    seen = []
    out = plan_ai.read_pages(plans, "1_floor_plans.pdf", pages, router=None, store=Store(tmp_path / "kg.sqlite"),
                             project="t", cache={}, log=lambda m: None, progress=lambda d, of: seen.append((d, of)))
    asked = [r for r in out if r["answer"]]
    assert [r["page"] for r in out] == pages  # in page order, whatever order they were answered in
    assert len(spans) >= 3
    assert max(e for _, e, _ in spans) - min(s for s, _, _ in spans) < 0.4 * 2  # together, not one after another
    assert len({t for _, _, t in spans}) > 1
    assert seen[0] == (0, len(asked)) and seen[-1] == (len(asked), len(asked))
    assert [d for d, _ in seen] == sorted(d for d, _ in seen)
    assert not any(k.startswith("_") for r in out for k in r)

    said = {}
    said["progress"] = lambda text, **far: said.update(text=text, **{k: v for k, v in far.items() if v is not None})
    on = page_progress(said, batch=6, typical=50)
    on(0, 8)  # two rounds of about 50 s
    assert said["text"] == "Reading 8 pages at once" and said["left"] == 100 and (said["done"], said["of"]) == (0, 8)
    on(7, 8)
    assert said["text"] == "Page 7 of 8 read" and 95 <= said["left"] <= 100
    said.clear()
    said["progress"] = lambda text, **far: said.update(text=text, **{k: v for k, v in far.items() if v is not None})
    on(8, 8)
    assert "left" not in said  # done: nothing left to say
    assert plan_ai.typical_seconds(Store(tmp_path / "kg.sqlite")) == plan_ai.TYPICAL_S  # no calls logged yet


def test_a_citation_reads_as_names_in_the_dock():
    """ux-review C2: `rel:unit:AHU1|feeds|unit:VAV12` reads "AHU-1 feeds VAV-12"; a page reads as its file and page."""
    from projectmodel.api.agent import cite_labels

    class Tools:
        names = {"unit:AHU1": "AHU-1", "unit:VAV12": "VAV-12"}

        def resolve(self, c):
            if c in self.names:
                return {"id": c, "kind": "equipment", "label": self.names[c]}
            if c.startswith("rel:"):
                return {"id": c, "kind": "relation", "label": "AHU-1 feeds VAV-12"}
            if c.startswith("src:"):
                return {"id": c, "kind": "page", "file": "M-401.pdf", "page": 2, "row": None}
            return None

    got = cite_labels(Tools(), ["unit:AHU1", "rel:unit:AHU1|hasPart|unit:VAV12", "src:M-401.pdf#p2", "pt:gone"])
    assert got == {"unit:AHU1": "AHU-1", "rel:unit:AHU1|hasPart|unit:VAV12": "AHU-1 has part VAV-12",
                   "src:M-401.pdf#p2": "M-401.pdf, page 2"}
