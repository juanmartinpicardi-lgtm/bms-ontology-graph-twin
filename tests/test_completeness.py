"""The completeness cards on top of the twin (completeness.py)."""

from projectmodel.completeness import completeness
from projectmodel.db.store import Edge, Node, Store


def node(store, id, kind, cls=None, conf=1.0, method="rule"):
    status = "confirmed" if method == "human" else None  # a person's decision; else the store decides
    store.write_source("p", f"t:{id}", 1, [Node(id, kind, id, cls, "f", "r", method, conf, status=status)])


def edge(store, src, rel, dst):
    store.write_source("p", f"t:{src}-{rel}-{dst}", 1, edges=[Edge(src, rel, dst, "f", "r", "rule", 1.0)])


def test_cards_count_what_they_say(tmp_path):
    s = Store(tmp_path / "kg.sqlite")
    node(s, "ahu", "equipment", "AHU")
    node(s, "vav", "equipment", "VAV")
    node(s, "x", "equipment", "Equipment", conf=0.5)            # not classed, not linked, proposed: not trusted
    node(s, "t1", "point", "Temp_Sensor")
    node(s, "t2", "point", "Temp_Sensor", conf=0.4, method="human")  # a person decided: trusted
    node(s, "t3", "point", None, conf=0.3)                      # on no equipment, to review
    edge(s, "ahu", "feeds", "vav")
    edge(s, "vav", "hasPoint", "t1")
    edge(s, "vav", "hasPoint", "t2")
    payload = {"equip": [{"id": "ahu", "floor_hint": "L1"}, {"id": "vav", "room": "r1"}, {"id": "x"}],
               "levels": [{"id": "L1"}], "source": "graph"}
    cards = {c.key: c for c in completeness(s, "p", payload)}
    assert round(cards["trusted"].share, 2) == round(4 / 6, 2) and cards["trusted"].sub.startswith("2 to review")
    assert round(cards["grouped"].share, 2) == 0.67 and cards["grouped"].sub == "2 of 3 points"
    assert round(cards["classed"].share, 2) == 0.67
    assert round(cards["linked"].share, 2) == 0.67 and "1 feeds" in cards["linked"].sub
    assert round(cards["twin"].share, 2) == 0.67 and cards["twin"].tone == "warn"
    assert "floors from the documents" in cards["twin"].sub


def test_a_floor_the_twin_placed_from_the_plans_counts_as_a_fact(tmp_path):
    """The graph's own floors move a stated floor to floor_src (twin_view.place): still a fact, not a guess."""
    s = Store(tmp_path / "kg.sqlite")
    payload = {"equip": [{"id": "a", "floor": "L1", "floor_src": "plans", "status": "confirmed"},
                         {"id": "b", "floor": "L1", "floor_src": "inferred", "status": "proposed"},
                         {"id": "c", "floor": "L2", "room": "r1", "floor_src": "plans", "status": "confirmed"}],
               "levels": [{"id": "L1", "name": "Level 1"}, {"id": "L2", "name": "Level 2"}], "source": "graph", "aspect": 0.5}
    twin = {c.key: c for c in completeness(s, "p", payload)}["twin"]
    assert round(twin.share, 2) == 0.67 and twin.sub.startswith("1 in rooms · 1 on a stated floor")
    from projectmodel.twin_view import summary
    t = summary(payload)
    assert (t["placed"], t["confirmed"], t["share"], t["measured"], t["aspect"]) == (2, 2, 0.6667, True, 0.5)
    assert [(lv["id"], lv["equipment"], lv["confirmed"], lv["placed"]) for lv in t["levels"]] == [("L1", 2, 1, 1), ("L2", 1, 1, 1)]


def test_an_empty_project_has_unmeasured_cards_and_no_twin_card_without_a_payload(tmp_path):
    cards = completeness(Store(tmp_path / "kg.sqlite"), "none")
    assert [c.key for c in cards] == ["trusted", "grouped", "classed", "linked", "controlled", "units", "site"]
    # nothing to count is not a failure: no red 0% (ux-review C9)
    assert all(c.share == 0 and not c.measured and c.tone == "none" for c in cards)


def test_what_the_input_lacks_is_not_measured_rather_than_red(tmp_path):
    s = Store(tmp_path / "kg.sqlite")
    node(s, "vav", "equipment", "VAV")
    node(s, "t1", "point", "Temp_Sensor")
    edge(s, "vav", "hasPoint", "t1")
    cards = {c.key: c for c in completeness(s, "p")}
    assert cards["grouped"].measured and cards["grouped"].tone == "good"
    for k in ("controlled", "units", "site"):  # names alone carry no controllers, units or site
        assert not cards[k].measured and cards[k].tone == "none" and cards[k].sub.startswith("not measured")
    assert cards["linked"].measured and cards["linked"].tone == "bad"  # equipment exists, none linked: a real gap
