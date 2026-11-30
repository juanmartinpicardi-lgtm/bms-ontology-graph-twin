"""A sketch's topology as D4 edit proposals, and the "interpret or keep as drawn?" answer (plan-delivery D10).

    read(store, km, sid, router=...)                         the vision model and the rules (read.py), saved on the row
    answer_gaps(store, km, project, sid, "interpret", person) the person's answer: journal (D5), maybe "Save as a rule?"
    to_proposals(store, km, tools, project, sid, person, as_system="chilled water plant")
    decide_all(store, km, project, sid, "confirm", person)   units first, then links

Every unit and every link becomes one proposal in `edit_proposals` (proposals.py): kind sketch_unit or sketch_link,
status proposed, method llm (the model read it) or rule (the rules settled it), its confidence, source `sketch` and the
sketch id. Its detail keeps the region of the image it came from (x0, y0, x1, y1 as shares of the width and height),
so a click on the proposal shows that part of the sketch; the node or edge a confirm writes keeps the same in attrs.
Pieces the checks would add to make it a working system are proposals too, marked `assumed`, at confidence 0.5,
only when the person said "interpret".

A unit whose tag is already in the graph (CH-1 on a plant that has CH-1) is not added again: its links go to that node.
`as_system` puts every equipment unit in a system ("add this sketch as the chilled water plant"): the system named
when the graph has it, else a new system node of the class the words name (Chilled_Water_System).
"""
from __future__ import annotations

import re

from .. import proposals as pr
from . import checks, store as st
from .read import read_sketch
from .rules import normal

AREA = "sketch_gap"  # the edit-rule area of the answer (memory.edit_rules)
CHOICES = ("interpret", "keep")
ASSUMED_CONFIDENCE = 0.5


class NeedsAnswer(pr.ProposalError):
    """The sketch does not look like a working system and nobody has said yet whether to interpret it."""


def read(store, km, sid: str, *, router=None, model: str | None = None) -> dict:
    s = st.get(store, sid)
    got = st.image(store, sid)
    if not s or not got:
        raise pr.ProposalError(f"No sketch {sid}.")
    from ..ai import ModelError, ModelUnavailable
    try:
        topo = read_sketch(got[0], km, router=router, store=store, project=s["project"], model=model,
                           hint=f"named {s['name']!r}")
    except (ModelError, ModelUnavailable) as e:
        return st.update(store, sid, status="failed", error=str(e)[:1000])
    return st.update(store, sid, status="read", read=topo, error=None)


# the answer ---------------------------------------------------------------------------------------------------------

def saved_rule(project: str, problems: list[dict]) -> dict | None:
    """A saved edit rule that answers for these problems ("interpret pumps with no loop"), the most specific scope
    first; it applies only when it covers every problem kind of the sketch with the same choice."""
    from .. import memory
    try:
        rules = memory.edit_rules(project, AREA)
    except Exception:  # noqa: BLE001 - no knowledge folder: no rule
        return None
    kinds = {p["kind"] for p in problems}
    picks = {}
    for r in rules:
        k = (r.get("when") or {}).get("problem")
        if k in kinds and k not in picks and (r.get("then") or {}).get("choice") in CHOICES:
            picks[k] = r
    if kinds and set(picks) == kinds and len({r["then"]["choice"] for r in picks.values()}) == 1:
        r = next(iter(picks.values()))
        return {"choice": r["then"]["choice"], "rule": f"{r['scope']}:{r.get('id')}"}
    return None


def answer_gaps(store, km, project: str, sid: str, choice: str, person: str, *, via: str = "click",
                heard: str = "") -> dict:
    """Interpret (the missing pieces become proposals, marked assumed) or keep it as drawn. One journal episode per
    problem kind, signed with {area sketch_gap, when {problem}, then {choice}}, so the same answer twice in a project
    asks "Save this as a rule?" (D5). Returns the sketch and the asks."""
    if choice not in CHOICES:
        raise pr.ProposalError("interpret or keep")
    s = _sketch(store, project, sid)
    probs = (s["read"] or {}).get("problems") or []
    if not probs:
        raise pr.ProposalError("This sketch looks like a working system: there is nothing to interpret.")
    from .. import memory_hooks
    asks = []
    for kind in dict.fromkeys(p["kind"] for p in probs):
        units = [u for p in probs if p["kind"] == kind for u in p["units"]]
        res = memory_hooks.action(
            store, "edit", person, f"{'Interpreted' if choice == 'interpret' else 'Kept as drawn'}: "
            f"{s['name']} ({kind.replace('_', ' ')}: {', '.join(units)})", project=project,
            action=f"sketch_{choice}", km=km,
            detail={"sketch": sid, "problem": kind, "units": units, "via": via, "heard": heard},
            rule={"area": AREA, "when": {"problem": kind}, "then": {"choice": choice}})
        asks += res.get("asks") or []
    gaps = {"choice": choice, "by": person, "at": st._now(), "via": via, "heard": heard or None}
    s = st.update(store, sid, gaps=gaps)
    added = []
    if s["status"] == "proposed" and choice == "interpret":  # already in Review: add the assumed pieces now
        added = _assumed_proposals(store, km, project, s, person)
        s = st.update(store, sid, proposals=s["proposals"] + [p["id"] for p in added])
    return {"sketch": s, "asks": asks, "added": [p["id"] for p in added]}


# proposals ----------------------------------------------------------------------------------------------------------

def _sketch(store, project: str, sid: str) -> dict:
    s = st.get(store, sid)
    if not s or s["project"] != project:
        raise pr.ProposalError(f"No sketch {sid} in {project}.")
    return s


def _graph_nodes(store, project: str) -> dict[str, dict]:
    """The graph's nodes by normalised label (and id), not rejected."""
    out = {}
    for r in store.conn.execute("SELECT id, label, class, kind FROM nodes WHERE project = ? AND status != 'rejected'",
                                (project,)):
        d = dict(r)
        out.setdefault(normal(d["label"]), d)
        out.setdefault(d["id"], d)
    return out


def _node_id(u: dict) -> str:
    prefix = {"controller": "ctrl", "network": "net"}.get(u["kind"], "eq")
    return f"{prefix}:{u['tag']}"


def _system(store, km, tools, project: str, words: str, existing: dict) -> dict | None:
    """The system the person named: in the graph already, or a new one of the class the words name."""
    words = (words or "").strip()
    if not words:
        return None
    if tools is not None:
        try:
            hit = pr.resolve(tools, km, words, "equipment")[0]
            cls = hit.get("class") or ""
            if hit.get("kind") == "system" or cls.endswith(("_System", "_Loop")) or "system" in (hit.get("kind") or ""):
                return {"id": hit["id"], "label": hit["name"], "class": cls, "new": False}
        except pr.ProposalError:
            pass
    cls = pr.class_of(km, words, "equipment")
    if not cls or not (cls.endswith("_System") or cls == "Water_System"):
        cls = pr.class_of(km, words + " system", "equipment") or "Water_System"
        if not cls.endswith("System"):
            cls = "Water_System"
    label = " ".join(w.capitalize() if w.islower() else w for w in re.sub(r"(?i)^(the|a|an)\s+", "", words).split())
    nid = "sys:" + re.sub(r"[^A-Za-z0-9]+", "-", label).strip("-").lower()
    if nid in existing:
        return {"id": nid, "label": existing[nid]["label"], "class": existing[nid]["class"], "new": False}
    return {"id": nid, "label": label, "class": cls, "new": True}


def _attrs(s: dict, item: dict, assumed: bool) -> dict:
    topo = s["read"] or {}
    return {"sketch": s["id"], "sketch_name": s["name"], "region": item.get("region"), "assumed": assumed,
            "read_by": (topo.get("read") or {}).get("model"), "read_method": item.get("method", "rule"),
            "written": item.get("written") or item.get("tag"), **({"medium": item["medium"]} if item.get("medium")
                                                                   else {}),
            **{k: v for k, v in (item.get("attrs") or {}).items()}}


def _plan(store, km, tools, project: str, s: dict, person: str, units: list[dict], links: list[dict],
          system: dict | None, assumed: bool, ids: dict[str, str], matched: set | None = None) -> list[dict]:
    """Proposals for these units and links (ids: tag -> node id, filled as units are planned)."""
    existing = _graph_nodes(store, project)
    out = []
    kw = {"person": person, "source": "sketch", "source_ref": s["id"]}
    for u in units:
        hit = existing.get(normal(u["tag"]))
        if hit and (not u.get("class") or not hit.get("class") or hit["class"] == u["class"]
                    or km.is_a(hit["class"], u["class"]) or km.is_a(u["class"], hit["class"])):
            ids[u["tag"]] = hit["id"]
            if matched is not None:
                matched.add(u["tag"])
            continue
        nid = _node_id(u)
        ids[u["tag"]] = nid
        if nid in existing:
            continue
        cls = u.get("class") or "Equipment"
        ops = [{"op": "add_node", "id": nid, "kind": u["kind"], "class": cls, "label": u["tag"],
                "attrs": _attrs(s, u, assumed)}]
        if system and u["kind"] == "equipment" and not cls.endswith("_System"):
            ops.append({"op": "add_edge", "src": system["id"], "rel": "hasPart", "dst": nid,
                        "attrs": {"sketch": s["id"], "assumed": assumed}})
        summary = (f"{'Assumed' if assumed else 'Add'} {u['tag']} ({cls.replace('_', ' ')})"
                   + (f" in {system['label']}" if system and len(ops) > 1 else "") + f", from sketch {s['name']}")
        out.append(pr.propose(store, project, "sketch_unit", summary, ops, method="llm" if u.get("method") == "llm"
                              else "rule", confidence=ASSUMED_CONFIDENCE if assumed else float(u["confidence"]),
                              detail={"sketch": s["id"], "sketch_name": s["name"], "tag": u["tag"], "class": cls,
                                      "kind": u["kind"], "region": u.get("region"), "assumed": assumed,
                                      "why": u.get("why", ""), "words": u.get("words", ""), "node": nid,
                                      "system": system}, **kw))
    for ln in links:
        src, dst = ids.get(ln["src"]), ids.get(ln["dst"])
        if not src or not dst:
            continue
        ops = [{"op": "add_edge", "src": src, "rel": ln["rel"], "dst": dst, "attrs": _attrs(s, ln, assumed)}]
        rel = {"feeds": "feeds", "hasPart": "has part", "isOnNetwork": "is on", "controls": "controls"}[ln["rel"]]
        summary = (f"{'Assumed: ' if assumed else ''}{ln['src']} {rel} {ln['dst']}"
                   + (f" ({ln['medium']})" if ln.get("medium") and ln["rel"] == "feeds" else "")
                   + f", from sketch {s['name']}")
        out.append(pr.propose(store, project, "sketch_link", summary, ops, method="llm" if ln.get("method") == "llm"
                              else "rule", confidence=ASSUMED_CONFIDENCE if assumed else float(ln["confidence"]),
                              detail={"sketch": s["id"], "sketch_name": s["name"], "src": ln["src"], "rel": ln["rel"],
                                      "dst": ln["dst"], "medium": ln.get("medium"), "region": ln.get("region"),
                                      "assumed": assumed, "why": ln.get("why", "")}, **kw))
    return out


def _ids(store, project: str, s: dict) -> dict[str, str]:
    """Tag -> node id for the units this sketch already proposed or matched."""
    out = {}
    for pid in s["proposals"]:
        p = pr.get(store, pid)
        if p and p["kind"] == "sketch_unit":
            out[p["detail"]["tag"]] = p["detail"]["node"]
    existing = _graph_nodes(store, project)
    for u in (s["read"] or {}).get("units") or []:
        if u["tag"] not in out and (hit := existing.get(normal(u["tag"]))):
            out[u["tag"]] = hit["id"]
    return out


def _assumed_proposals(store, km, project: str, s: dict, person: str) -> list[dict]:
    probs = (s["read"] or {}).get("problems") or []
    units = [u for p in probs for u in p["fix"]["units"]]
    links = [x for p in probs for x in p["fix"]["links"]]
    system = (s["read"] or {}).get("system")
    ids = _ids(store, project, s)
    return _plan(store, km, None, project, s, person, units, links, system, True, ids)


def to_proposals(store, km, tools, project: str, sid: str, person: str, *, as_system: str = "",
                 gaps: str | None = None, via: str = "click", heard: str = "") -> dict:
    """Every unit and link of a read sketch as a waiting proposal (module docstring). When it does not look like a
    working system and nobody answered, raises NeedsAnswer with the question, unless a saved rule answers it (named in
    the result as `rule`)."""
    s = _sketch(store, project, sid)
    if s["status"] == "proposed":
        raise pr.ProposalError(f"{s['name']} is already in Review ({len(s['proposals'])} proposals).")
    if s["status"] != "read":
        raise pr.ProposalError(f"{s['name']} has not been read yet ({s['status']}).")
    topo = s["read"]
    probs = topo.get("problems") or []
    rule = None
    if probs and gaps:
        s = answer_gaps(store, km, project, sid, gaps, person, via=via, heard=heard)["sketch"]
    elif probs and not (s["gaps"] or {}).get("choice"):
        if hit := saved_rule(project, probs):
            rule = hit["rule"]
            s = st.update(store, sid, gaps={"choice": hit["choice"], "by": "rule", "rule": rule, "at": st._now()})
        else:
            raise NeedsAnswer(checks.ask_text(probs), [{"choice": c} for c in CHOICES])
    existing = _graph_nodes(store, project)
    system = _system(store, km, tools, project, as_system, existing)
    made = []
    if system and system["new"]:
        made.append(pr.propose(
            store, project, "sketch_unit", f"Add {system['label']} ({system['class'].replace('_', ' ')}), from sketch "
            f"{s['name']}", [{"op": "add_node", "id": system["id"], "kind": "equipment", "class": system["class"],
                              "label": system["label"], "attrs": {"sketch": sid, "sketch_name": s["name"],
                                                                  "named_by": person}}],
            person=person, source="sketch", source_ref=sid, method="rule", confidence=0.9,
            detail={"sketch": sid, "sketch_name": s["name"], "tag": system["label"], "class": system["class"],
                    "kind": "equipment", "region": None, "assumed": False, "node": system["id"],
                    "why": f"the person asked for “{as_system}”", "system_node": True}))
    ids: dict[str, str] = {}
    matched: set[str] = set()
    made += _plan(store, km, tools, project, s, person, topo["units"], topo["links"], system, False, ids, matched)
    topo = {**topo, "system": system, "matched": sorted(matched)}  # units already in the graph: no proposal
    s = st.update(store, sid, read=topo, as_system=as_system or None)
    if probs and (s["gaps"] or {}).get("choice") == "interpret":
        made += _plan(store, km, tools, project, s, person, [u for p in probs for u in p["fix"]["units"]],
                      [x for p in probs for x in p["fix"]["links"]], system, True, ids)
    s = st.update(store, sid, status="proposed", proposals=[p["id"] for p in made])
    return {"sketch": s, "proposals": made, "matched": sorted(set(matched)), "rule": rule,
            "summary": summary_text(s, made, matched, system)}


def summary_text(s: dict, made: list[dict], matched: list[str], system: dict | None) -> str:
    units = sum(p["kind"] == "sketch_unit" for p in made)
    links = sum(p["kind"] == "sketch_link" for p in made)
    assumed = sum(bool(p["detail"].get("assumed")) for p in made)
    bits = [f"{units} unit{'s' if units != 1 else ''}", f"{links} link{'s' if links != 1 else ''}"]
    out = f"{s['name']}: {' and '.join(bits)} wait in Review"
    if assumed:
        out += f" ({assumed} assumed)"
    if matched:
        out += f"; {', '.join(sorted(set(matched))[:6])} already in the graph"
    if system:
        out += f"; in {system['label']}"
    return out + "."


def decide_all(store, km, project: str, sid: str, decision: str, person: str, ids: list[str] | None = None,
               via: str = "click", heard: str = "") -> dict:
    """Confirm or reject this sketch's waiting proposals (or only `ids`): units first, so their links have both ends.
    A link whose unit was rejected (or is not in the graph) is rejected with it."""
    s = _sketch(store, project, sid)
    want = [p for pid in (ids or s["proposals"]) if (p := pr.get(store, pid)) and p["status"] == "proposed"
            and p["id"] in s["proposals"]]
    order = sorted(want, key=lambda p: (p["kind"] != "sketch_unit", not p["detail"].get("system_node")))
    done, failed = [], []
    for p in order:
        d = decision
        if decision == "confirm" and p["kind"] == "sketch_link":
            ends = {o["src"] for o in p["ops"]} | {o["dst"] for o in p["ops"]}
            gone = [e for e in ends if not store.conn.execute(
                "SELECT 1 FROM nodes WHERE project = ? AND id = ? AND status != 'rejected'", (project, e)).fetchone()]
            if gone:
                d = "reject"
        try:
            out = pr.decide(store, km, project, p["id"], d, person, via=via, heard=heard)
            done.append({"id": p["id"], "status": out["status"], "summary": p["summary"]})
        except pr.ProposalError as e:
            failed.append({"id": p["id"], "why": str(e)})
    return {"sketch": st.get(store, sid), "decided": done, "failed": failed}


def view(store, s: dict) -> dict:
    """A sketch with its proposals' current status, for the page and the agent."""
    props = [pr.get(store, pid) for pid in s["proposals"]]
    props = [p for p in props if p]
    topo = s["read"] or {}
    return {**{k: v for k, v in s.items() if k != "read"}, "topology": {k: v for k, v in topo.items()
                                                                        if k not in ("answer",)},
            "ask": checks.ask_text(topo.get("problems") or []) if not (s["gaps"] or {}).get("choice") else "",
            "proposal_rows": [{"id": p["id"], "kind": p["kind"], "summary": p["summary"], "status": p["status"],
                               "confidence": p["confidence"], "method": p["method"], "detail": p["detail"],
                               "decided_by": p.get("decided_by")} for p in props],
            "counts": {st_: sum(p["status"] == st_ for p in props) for st_ in ("proposed", "confirmed", "rejected")}}
