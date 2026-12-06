"""The agent's read tools for a building in the guided setup (before it is a project).

    tools = SetupTools(Intake("medical-dental-clinic"))
    tools.overview()                       what the building is, which steps are done, what was found, what waits
    tools.find("ef6")                      facts by tag, name, class, room, floor ("ef6", "EF-6" and "EF 6" are one)
    tools.item("place:EF6")                one fact: what it says, where it was read, its status, what is not known yet
    tools.questions()                      what waits for the person in Review

A building in the setup has no graph yet: what the completed steps read is kept as facts (intake/state.py), each with
its source (file, sheet, page), its method and confidence, and a status (confirmed, proposed, rejected). These tools
read those facts, and only this building's: the agent never answers from another building while a person is in a
setup (api/agent.py picks the scope from the screen).

`screen_packet` is the standing context of a turn, built by rules: the building, its steps, the selected item and
the items the question names. Everything in it is a fact a tool would return, so the answer may cite it.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

from ..intake import steps as intake_steps
from ..intake.state import AUTO_ACCEPT, Intake

# Geometry and reader internals: large, and of no use in an answer.
HEAVY = {"outline", "occurrences", "crop", "geo", "registration", "anchor", "unit_xy", "at_xy", "box", "polygon",
         "groups", "ai", "bbox"}
FLOOR_WORDS = {"RF": "roof", "ROOF": "roof", "B": "basement"}
STATUS_NOTE = {
    "confirmed": "confirmed (a person answered, or the reader was sure enough for the auto-accept rule)",
    "proposed": "proposed by the reader, not confirmed yet",
    "rejected": "rejected by a person"}
TAG = re.compile(r"\b([A-Za-z]{1,5})[\s\-_.]?(\d{1,4}(?:[\s\-_.]?\d{1,4}){0,2}[A-Za-z]?)\b")


def norm(s: Any) -> str:
    """A tag as one comparable word: "ef6", "EF-6", "EF 6" and "EF-06" are all EF6."""
    t = re.sub(r"[^A-Z0-9]+", "", str(s or "").upper())
    return re.sub(r"(?<![0-9])0+(?=[0-9])", "", t)


def tags_in(text: str) -> list[str]:
    """The tags a sentence names, normalised: "what is this ef6 device" -> ["EF6"]."""
    return list(dict.fromkeys(norm(a + b) for a, b in TAG.findall(text or "")))


def _floor_name(code: Any) -> str:
    return FLOOR_WORDS.get(str(code or "").upper(), str(code or ""))


class SetupTools:
    """Read tools over one building's setup facts. No model, no writes."""

    def __init__(self, intake: Intake):
        self.it = intake
        self.slug = intake.slug
        self.name = intake.name
        self._facts: list[dict] | None = None

    # facts ------------------------------------------------------------------------------------------------------

    def facts(self) -> list[dict]:
        if self._facts is None:
            self._facts = self.it.facts()
        return self._facts

    @staticmethod
    def tag_of(f: dict) -> str:
        d = f.get("data") or {}
        return str(d.get("tag") or d.get("number") or d.get("name") or "")

    def where(self, f: dict) -> dict:
        """Where a fact was read: the file, the sheet, and the page as a person counts it (from 1)."""
        s = f.get("src") or {}
        out = {"file": s.get("file"), "sheet": s.get("sheet"),
               "page": s["page"] + 1 if isinstance(s.get("page"), int) else None, "row": s.get("row")}
        return {k: v for k, v in out.items() if v not in (None, "")}

    def brief(self, f: dict) -> dict:
        d = f.get("data") or {}
        out: dict[str, Any] = {"id": f["id"], "kind": f["kind"], "label": f["label"], "status": f["status"],
                               "confidence": round(float(f.get("conf") or 0), 2), "method": f.get("method"),
                               "read_in": self.where(f)}
        for k in ("tag", "class", "floor", "room", "number", "name"):
            if d.get(k) not in (None, ""):
                out[k] = _floor_name(d[k]) if k == "floor" else d[k]
        if f["status"] == "proposed":
            out["waits_for"] = "your answer in Review" if f.get("ask") else "another document to agree"
        return out

    # the tools --------------------------------------------------------------------------------------------------

    def overview(self) -> dict:
        """The building: what it is, each step (done or not, its files, what it found), and what waits."""
        from ..intake import examples
        it, ex = self.it, examples.get(self.it.example)
        steps = []
        for s in intake_steps.STEPS:
            if not s.types:
                continue
            fs = it.facts(s.id)
            c = Counter(f["status"] for f in fs)
            steps.append({
                "step": s.id, "title": s.title, "done": it.done(s.id),
                "files": [{"name": f["name"], **({"pages": f["pages"]} if f.get("pages") else {})}
                          for f in it.files(s.id)],
                **({"found": dict(Counter(f["kind"] for f in fs)), "confirmed": c["confirmed"],
                    "proposed": c["proposed"], "rejected": c["rejected"],
                    "questions_for_you": sum(1 for f in fs if f["status"] == "proposed" and f.get("ask"))}
                   if it.done(s.id) else {"will_add": s.builds}),
                **({"read_again": intake_steps.stale(it, s.id)} if it.done(s.id) and intake_steps.stale(it, s.id)
                   else {})})
        allf = self.facts()
        loc = it.location or {}
        out: dict[str, Any] = {
            "building": self.name, "state": "in the guided setup: not a project yet",
            "address": it.s.get("address") or loc.get("address") or None,
            "located": bool(it.location),
            "example": {"what": ex.kind, "owner": ex.owner, "about": ex.blurb,
                        "floor_plans_only": ex.plans_only} if ex else None,
            "steps": steps,
            "steps_done": [s["title"] for s in steps if s["done"]],
            "steps_not_done": [s["title"] for s in steps if not s["done"]],
            "totals": {"facts": len(allf), **dict(Counter(f["status"] for f in allf))},
            "questions_for_you": len(it.open_questions()),
            "published_as_project": (it.s.get("published") or {}).get("project"),
            "note": "Everything here was read from the documents of this building's setup. Proposed items are the "
                    "readers' proposals, not confirmed facts."}
        floors = [f for f in allf if f["kind"] == "floor"]
        if floors:
            out["floors"] = [{"id": f["id"], "name": f["label"], "rooms": (f["data"] or {}).get("rooms"),
                              "read_in": self.where(f)} for f in floors]
        units = Counter((f["data"] or {}).get("class") or "unit" for f in allf
                        if f["kind"] == "placement" and f["status"] != "rejected")
        if units:
            out["units_on_the_plans"] = dict(units)
        return {k: v for k, v in out.items() if v is not None}

    def find(self, query: str = "", kind: str = "", status: str = "", step: str = "", floor: str = "",
             limit: int = 25) -> dict:
        """Facts by what a person would type: a tag in any spelling, a room number or name, a class, a floor."""
        nq = norm(query)
        words = [w for w in re.findall(r"[a-z0-9]+", (query or "").lower()) if len(w) > 1]
        nf = norm(floor) if floor else ""
        hits: list[tuple[int, dict]] = []
        for f in self.facts():
            d = f.get("data") or {}
            if kind and f["kind"] != kind:
                continue
            if status and f["status"] != status:
                continue
            if step and f.get("step") != step:
                continue
            if nf and nf not in (norm(d.get("floor")), norm(_floor_name(d.get("floor")))):
                continue
            if not nq:
                hits.append((5, f))
                continue
            tag = norm(self.tag_of(f)) or norm(d.get("normal"))
            hay = " ".join(str(x) for x in (f["label"], d.get("class"), d.get("name"), d.get("room"),
                                            _floor_name(d.get("floor")), f["kind"])).lower()
            if nq in (tag, norm(d.get("normal")), norm(f["id"].split(":", 1)[-1])):
                rank = 0
            elif tag and (tag.startswith(nq) or nq.startswith(tag)) and len(nq) > 2 and len(tag) > 2:
                rank = 1
            elif nq in norm(hay) and len(nq) > 2:
                rank = 2
            elif words and all(w in hay.replace("_", " ") for w in words):
                rank = 3
            else:
                continue
            hits.append((rank, f))
        hits.sort(key=lambda h: (h[0], h[1]["label"]))
        exact = [f for r, f in hits if r == 0]
        if nq and exact:  # the tag itself was found: looser matches ("EF" and "6" somewhere) would only blur it
            hits = [h for h in hits if h[0] <= 1]
        out = {"building": self.name, "searched": f"what the setup of {self.name} has read so far",
               "total": len(hits), "items": [self.brief(f) for _, f in hits[:max(1, min(int(limit or 25), 60))]]}
        if nq and exact:
            out["exact"] = [f["id"] for f in exact]
        if not hits:
            done = [s.title for s in intake_steps.STEPS if s.types and self.it.done(s.id)]
            out["note"] = (f"Nothing matching “{query}” in what was read so far "
                           f"({', '.join(done) if done else 'no step has been read yet'}). A later step may add it.")
        elif len(hits) > len(out["items"]):
            out["note"] = f"{len(hits) - len(out['items'])} more: narrow the search (kind, status, step, floor)."
        return out

    def item(self, item_id: str) -> dict:
        """One fact with what it says, where it was read, how sure the reader is, and what is still unknown."""
        f = self.resolve_fact(item_id)
        if f is None:
            return {"error": f"no item {item_id!r} in the setup of {self.name}; use setup_find to get its id"}
        d = {k: v for k, v in (f.get("data") or {}).items() if k not in HEAVY and v not in (None, "", [], {})}
        if "floor" in d:
            d["floor"] = _floor_name(d["floor"])
        out: dict[str, Any] = {**self.brief(f), "building": self.name, "details": d,
                               "status_means": STATUS_NOTE.get(f["status"], f["status"])}
        ai = (f.get("data") or {}).get("ai")
        if isinstance(ai, dict) and ai.get("why"):
            out["reader_note"] = ai["why"]
        outline = (f.get("data") or {}).get("outline")
        if isinstance(outline, dict):
            out["outline"] = {k: outline.get(k) for k in ("area_sqft", "status", "why", "shares_with")
                              if outline.get(k) not in (None, "", [])}
        if f.get("ask"):
            ask = f["ask"]
            out["question_for_you"] = {"q": ask.get("q"), "options": [o.get("label") for o in ask.get("options", [])]}
        if f.get("decided"):
            out["decided_by_a_person"] = f["decided"]
        if f["status"] == "proposed" and not f.get("ask"):
            out["why_proposed"] = (f"The reader's confidence is {round(float(f.get('conf') or 0), 2)}, below the "
                                   f"{AUTO_ACCEPT} needed to accept on its own: it waits for another document to "
                                   "agree (a tag on a plan waits for its schedule row).")
        tag = norm(self.tag_of(f))
        if tag:
            same = [self.brief(x) for x in self.facts() if x["id"] != f["id"] and norm(self.tag_of(x)) == tag]
            if same:
                out["same_tag_elsewhere"] = same[:8]
        room = (f.get("data") or {}).get("room")
        if room:
            r = next((x for x in self.facts() if x["kind"] == "room" and norm(self.tag_of(x)) == norm(room)), None)
            if r:
                out["room"] = self.brief(r)
        out["not_known_yet"] = self.not_known_yet()
        return out

    def questions(self, step: str = "", limit: int = 30) -> dict:
        qs = self.it.open_questions(step or None)
        by_step = Counter(q.get("step") for q in qs)
        return {"building": self.name, "total": len(qs), "by_step": dict(by_step),
                "questions": [{"id": q["id"], "about": q["label"], "q": (q.get("ask") or {}).get("q"),
                               "options": [o.get("label") for o in (q.get("ask") or {}).get("options", [])][:8],
                               "spot_check": bool((q.get("ask") or {}).get("spot")), "read_in": self.where(q)}
                              for q in qs[:max(1, min(int(limit or 30), 60))]],
                "where": "Answer them in the setup's Review tab, or in the step that asked."}

    def not_known_yet(self) -> list[dict]:
        """What the steps not read yet would add: the honest list of what an answer cannot say."""
        return [{"step": s.title, "would_add": s.builds} for s in intake_steps.STEPS
                if s.types and not self.it.done(s.id)]

    # citations and context ----------------------------------------------------------------------------------------

    def resolve_fact(self, item_id: str) -> dict | None:
        item_id = str(item_id or "")
        f = self.it.fact(item_id)
        if f is not None:
            return f
        n = norm(item_id.split(":", 1)[-1])
        if not n:
            return None
        hits = [x for x in self.facts() if n in (norm(self.tag_of(x)), norm((x.get("data") or {}).get("normal")))]
        units = [x for x in hits if x["kind"] not in ("room", "floor")]
        return (units or hits or [None])[0]

    def resolve(self, cite: str) -> dict | None:
        """A cited id as {kind, label}: for the citation check and the chip's words."""
        f = self.it.fact(str(cite))
        return {"kind": f["kind"], "label": self.tag_of(f) or f["label"]} if f else None

    def mentioned(self, question: str, limit: int = 4) -> list[dict]:
        """The items a question names by tag ("what is this ef6 device"), found by rules."""
        out, seen = [], set()
        for t in tags_in(question):
            for f in self.facts():
                if f["id"] in seen or f["kind"] in ("floor",):
                    continue
                if t in (norm(self.tag_of(f)), norm((f.get("data") or {}).get("normal"))):
                    seen.add(f["id"])
                    out.append(f)
        units = [f for f in out if f["kind"] != "room"] or out
        return [self.card(f) for f in units[:limit]]

    def card(self, f: dict) -> dict:
        """A fact as the context packet carries it: the brief, the reader's note and what is not known yet."""
        full = self.item(f["id"])
        return {k: full[k] for k in ("id", "kind", "label", "status", "status_means", "confidence", "method",
                                     "read_in", "tag", "class", "floor", "room", "reader_note", "question_for_you",
                                     "why_proposed", "waits_for") if k in full}

    def screen_packet(self, selection: list[str], question: str = "") -> dict:
        """The standing context for one turn in this building's setup."""
        ov = self.overview()
        packet: dict[str, Any] = {
            "scope": {"kind": "setup", "building": self.name,
                      "note": "Your tools read this building's setup only. It is not a project yet."},
            "building": {k: ov[k] for k in ("building", "state", "address", "located", "example", "steps_done",
                                            "steps_not_done", "totals", "questions_for_you", "floors",
                                            "units_on_the_plans", "published_as_project") if k in ov},
            "steps": [{k: s[k] for k in ("title", "done", "files", "found", "questions_for_you", "read_again")
                       if k in s} for s in ov["steps"]],
            "not_known_yet": self.not_known_yet()}
        picked = [f for i in selection if (f := self.it.fact(i)) is not None]
        if picked:
            packet["selected_on_screen"] = [self.card(f) for f in picked[:3]]
        named = [c for c in self.mentioned(question) if c["id"] not in {f["id"] for f in picked}]
        if named:
            packet["named_in_question"] = named
        return packet


SETUP_TOOLS = [
    {"name": "setup_overview",
     "description": "The building being set up: what it is, each setup step (done or not, its documents, what it "
                    "found), the floors, the units seen on the plans, and how many questions wait for the person.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "setup_find",
     "description": "Search what the setup has read so far in this building: units and where they sit (placement), "
                    "rooms, floors, and what later steps add. `query` is a tag in any spelling (ef6, EF-6, EF 6), a "
                    "room number or name, or a class (exhaust fan). Returns ids to cite.",
     "input_schema": {"type": "object", "properties": {
         "query": {"type": "string"},
         "kind": {"type": "string", "description": "placement | room | floor | issue | … (a fact kind)"},
         "status": {"type": "string", "enum": ["confirmed", "proposed", "rejected"]},
         "step": {"type": "string", "description": "plans | schedules | sequences | submittal | bms"},
         "floor": {"type": "string", "description": "L1, L2, roof…"},
         "limit": {"type": "integer"}}}},
    {"name": "setup_item",
     "description": "One item read in the setup, by id (from setup_find or the context): what it says, the file, "
                    "sheet and page it was read on, its status (confirmed or only proposed), the reader's note, the "
                    "question it raised, and what is not known yet because later steps have not been read.",
     "input_schema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "setup_questions",
     "description": "The questions waiting for the person in this building's Review, optionally for one step.",
     "input_schema": {"type": "object", "properties": {"step": {"type": "string"}, "limit": {"type": "integer"}}}},
]
SETUP_NAMES = {t["name"] for t in SETUP_TOOLS}


def call_setup(tools: SetupTools, name: str, args: dict | None = None) -> dict:
    args = args or {}
    try:
        if name == "setup_overview":
            return tools.overview()
        if name == "setup_find":
            return tools.find(**{k: args[k] for k in ("query", "kind", "status", "step", "floor", "limit")
                                 if args.get(k) not in (None, "")})
        if name == "setup_item":
            return tools.item(str(args.get("id") or ""))
        if name == "setup_questions":
            return tools.questions(str(args.get("step") or ""), int(args.get("limit") or 30))
    except (TypeError, ValueError) as e:
        return {"error": str(e)}
    return {"error": f"no setup tool {name}"}
