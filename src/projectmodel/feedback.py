"""Feedback from the people testing the app: what they tell the product team, and where each point stands.

Three ways in, one report out:

    feedback mode    the person uses the app as usual and says or types what they see. Each remark is kept as a note
                     with the screen it was made on (the page, the building, what was selected), its kind, and the
                     reason, which one short follow-up question asks for.
    interview mode   a calm interviewer says it is here to gather their feedback, then lets them say what they need
                     in their own words: it invites more on each point, plays the point back in a short summary and
                     gets their yes before asking for the next one. It never asks who they are or how they used the
                     app (prompt feedback_interview: by voice with Gemini Live in the browser, or in writing). The
                     transcript is written up as separate points. The audio is never kept.
    files            any file, with a line on what to look at.

Each one is a draft the person edits, then sends. Sent feedback shows on their Feedback page with where each point
stands (New, Seen, Planned, Shipped, Won't do) and the product team's reply; the admin sets those in the inbox.
No email is sent, either way.

Models: a typed remark's kind and follow-up (prompt feedback_note: Hydrogen, then Opus), the interview in writing
(feedback_next: Opus, then Argon) and the write-up (feedback_report: Opus, then Argon). Every call is logged with its
cost, as every model call. With models off, rules do the same work more plainly, so nothing here needs a model.

    create(store, email, name, how, title)       -> the new draft
    get(store, fid) / mine(store, email) / inbox(store)
    save(store, doc)                             write a changed doc back
    classify(text, ...)                          -> {"kind", "follow_up", "model", "cost_usd"}
    next_question(turns, person, ...)            -> {"say", "topic", "done", "model"}
    write_up(turns, person, ...)                 -> {"title", "summary", "items", "quotes", "model", "cost_usd"}
"""
from __future__ import annotations

import json
import re
import secrets
import time
from typing import Any

from .db.store import Store

KINDS = ("Idea", "Problem", "Question", "Praise", "Note")
STATUSES = ("New", "Seen", "Planned", "Shipped", "Won't do")
HOWS = {"mode": "Feedback mode", "interview": "Interview", "files": "Files"}
MAX_ITEMS, MAX_FILES, MAX_FILE_BYTES = 80, 10, 25 * 1024 * 1024
TEXT_LEN = 2000

# The interview is free form, one point at a time: the person says what they need, the interviewer invites more,
# plays the point back in a short summary, gets their yes, and asks for the next one. It never asks who they are or
# how they used the app. Each point goes through these phases, in order: (phase, what happens in it).
PHASES: list[tuple[str, str]] = [
    ("Your feedback", "they say, in their own words, what they need from the app"),
    ("Digging in", "one or two open invitations to say more about that point: the real case, why it matters, what "
                   "happens today, what good looks like"),
    ("Check it back", "a one- or two-sentence summary of the point as you understood it, and their yes or correction"),
    ("Anything else", "an open invitation to the next point; with one, back to the first phase"),
]
PHASE_NAMES = [p for p, _ in PHASES]
OPENING = ("Hi {person}. I'm here to gather your feedback on Graph Builder. Tell me in your own words what you need "
           "from it: what works, what doesn't, what's missing. I'll ask a few questions along the way to understand "
           "better, and I'll check each point back with you. At the end you'll get a report you can change before "
           "anything is sent. Go ahead whenever you're ready.")
# the rules' own turns, when no model answers
DIGS = ("Tell me more about that. What does it look like on a real job?",
        "Why does that matter for you, and what happens today instead?")
CHECK = "Let me check I have it: "
CHECK_ASK = " Did I get that right?"
NEXT_POINT = "What else would you need from it?"
CLOSING = "Thank you. I'll write up the points we went through: you can change the report before anything is sent."
DONE_WORDS = re.compile(r"^\W*(no,? )?(that'?s (all|it)|we(?:'re| are) done|i'?m done|stop|no more|nothing else|end)\W*$",
                        re.I)
# a plain "no" ends it only as the answer to "what else?", never to "did I get that right?"
NO_MORE = re.compile(r"^\W*(no|nope|nothing|not really|no,? thanks?( you)?|i think that'?s (all|it))\W*$", re.I)
YES_WORDS = re.compile(r"^\W*(yes|yeah|yep|yup|right|correct|exactly|that'?s (right|it|correct)|spot on|sure)\b", re.I)


def new_id(prefix: str = "fb") -> str:
    return f"{prefix}-{secrets.token_hex(6)}"


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ---------------------------------------------------------------- storage

def _doc(r) -> dict:
    body = json.loads(r["body"])
    return {"id": r["id"], "person": r["person"], "name": r["name"], "how": r["how"], "status": r["status"],
            "title": r["title"], "created_at": r["created_at"], "updated_at": r["updated_at"], "sent_at": r["sent_at"],
            "summary": body.get("summary", ""), "items": body.get("items", []), "quotes": body.get("quotes", []),
            "files": body.get("files", []), "files_status": body.get("files_status", "New"),
            "reply": body.get("reply"), "comments": body.get("comments", []), "seconds": body.get("seconds", 0)}


def _body(doc: dict) -> str:
    return json.dumps({k: doc.get(k) for k in ("summary", "items", "quotes", "files", "files_status", "reply",
                                                "comments", "seconds")}, default=str)


def create(store: Store, email: str, name: str, how: str, title: str = "") -> dict:
    if how not in HOWS:
        raise ValueError(f"how must be one of {sorted(HOWS)}")
    fid = new_id()
    doc = {"summary": "", "items": [], "quotes": [], "files": [], "files_status": "New", "reply": None,
           "comments": [], "seconds": 0}
    with store.conn:
        store.conn.execute("INSERT INTO feedback (id, person, name, how, title, body) VALUES (?, ?, ?, ?, ?, ?)",
                           (fid, email, name, how, title.strip()[:160], _body(doc)))
    return get(store, fid)


def get(store: Store, fid: str) -> dict | None:
    r = store.conn.execute("SELECT * FROM feedback WHERE id = ?", (fid,)).fetchone()
    return _doc(r) if r is not None else None


def save(store: Store, doc: dict) -> dict:
    with store.conn:
        store.conn.execute(
            "UPDATE feedback SET title = ?, status = ?, body = ?, sent_at = ?, updated_at = datetime('now') WHERE id = ?",
            (doc["title"][:160], doc["status"], _body(doc), doc.get("sent_at"), doc["id"]))
    return get(store, doc["id"])


def delete(store: Store, fid: str) -> None:
    with store.conn:
        store.conn.execute("DELETE FROM feedback WHERE id = ?", (fid,))


def mine(store: Store, email: str) -> list[dict]:
    rows = store.conn.execute("SELECT * FROM feedback WHERE person = ? AND status != 'withdrawn'"
                              " ORDER BY updated_at DESC, id DESC", (email,)).fetchall()
    return [_doc(r) for r in rows]


def inbox(store: Store) -> list[dict]:
    rows = store.conn.execute("SELECT * FROM feedback WHERE status = 'sent' ORDER BY sent_at DESC, id DESC").fetchall()
    return [_doc(r) for r in rows]


def states(doc: dict) -> list[str]:
    """Where each point of a feedback stands (one entry for files-only feedback)."""
    return [i.get("status", "New") for i in doc["items"]] or [doc.get("files_status", "New")]


def summary(doc: dict) -> dict:
    """One row of a list: enough to draw it without the whole document."""
    st = states(doc)
    return {"id": doc["id"], "person": doc["person"], "name": doc["name"], "how": doc["how"], "status": doc["status"],
            "title": doc["title"] or default_title(doc), "created_at": doc["created_at"], "updated_at": doc["updated_at"],
            "sent_at": doc["sent_at"], "points": len(doc["items"]), "files": len(doc["files"]),
            "states": {s: st.count(s) for s in STATUSES if s in st}, "replied": bool(doc.get("reply"))}


def default_title(doc: dict) -> str:
    if doc["how"] == "interview":
        return "Feedback interview"
    if doc["how"] == "files":
        return "Files for the product team"
    places = list(dict.fromkeys((i.get("screen") or {}).get("title") or "" for i in doc["items"]))
    places = [p for p in places if p]
    return f"Notes on {places[0]}" if len(places) == 1 else "Notes from feedback mode"


def clean_item(raw: dict, old: dict | None = None) -> dict:
    """One point, as stored: only the fields we keep, trimmed. `old` keeps what the person can't change (its screen,
    where it stands)."""
    old = old or {}
    kind = raw.get("kind") if raw.get("kind") in KINDS else old.get("kind", "Note")
    return {"id": old.get("id") or raw.get("id") or new_id("n"), "kind": kind,
            "text": " ".join(str(raw.get("text", old.get("text", ""))).split())[:TEXT_LEN],
            "why": " ".join(str(raw.get("why", old.get("why", "")) or "").split())[:TEXT_LEN],
            "follow_up": old.get("follow_up", raw.get("follow_up", "")) or "",
            "screen": old.get("screen") if old else clean_screen(raw.get("screen")),
            "pin": old.get("pin") if old else clean_pin(raw.get("pin")),
            "area": str(raw.get("area", old.get("area", "")) or "")[:80],
            "via": old.get("via") or (raw.get("via") if raw.get("via") in ("text", "voice", "interview", "added") else "text"),
            "status": old.get("status", "New"), "at": old.get("at") or now_iso()}


def clean_screen(sc: Any) -> dict | None:
    """The screen a note was made on, as the page told the agent (state.tsx Screen): where, and what was in view."""
    if not isinstance(sc, dict):
        return None
    ref = lambda r: {"kind": str(r.get("kind", ""))[:40], "id": str(r.get("id", ""))[:200], "label": str(r.get("label", ""))[:160]} \
        if isinstance(r, dict) else None  # noqa: E731
    out = {"path": str(sc.get("path", ""))[:400], "page": str(sc.get("page", ""))[:60], "title": str(sc.get("title", ""))[:160],
           "project": str(sc.get("project") or "")[:160], "project_name": str(sc.get("project_name") or "")[:160],
           "focus": ref(sc.get("focus")), "floor": ref(sc.get("floor")), "document": ref(sc.get("document")),
           "setup_step": ref(sc.get("setup_step")),
           "selection": [x for x in (ref(r) for r in (sc.get("selection") or [])[:8]) if x],
           "seen": str(sc.get("seen") or "")[:1500],
           "size": [int(x) for x in sc.get("size", [])[:2]] if isinstance(sc.get("size"), list) else None,
           "theme": str(sc.get("theme") or "")[:10]}
    return out


def clean_pin(pin: Any) -> dict | None:
    """What the person pointed at (Alt + click): the words on it and where it sat on the screen, as fractions."""
    if not isinstance(pin, dict) or not pin.get("label"):
        return None
    f = lambda v: max(0.0, min(1.0, float(v))) if isinstance(v, (int, float)) else 0.0  # noqa: E731
    return {"label": str(pin["label"])[:160], "role": str(pin.get("role", ""))[:40], "x": f(pin.get("x")), "y": f(pin.get("y"))}


def place(sc: dict | None) -> str:
    """"Alpha › Review": where a note was made, in words."""
    if not sc:
        return ""
    return " › ".join(x for x in (sc.get("project_name") or (sc.get("project") or "").split("/")[0], sc.get("title")) if x)


# ---------------------------------------------------------------- rules (always there; the models' fallback)

_KIND_RULES: list[tuple[str, re.Pattern]] = [
    ("Question", re.compile(r"\?\s*$|^(how|why|what|where|when|which|can|could|does|do|is|are|should)\b", re.I)),
    ("Problem", re.compile(r"\b(bug|broken|wrong|doesn'?t|does not|didn'?t|can'?t|cannot|won'?t|never|error|fail\w*|missing"
                           r"|slow|confus\w+|unclear|stuck|nothing (says|happens|shows)|hard to|not (right|working|clear))\b", re.I)),
    ("Idea", re.compile(r"\b(should|could|would (be|like|love|add)|i'?d (add|like|want|love)|add|wish|maybe|what if|let me"
                        r"|option to|instead|export only|need(s)? (a|an|to))\b", re.I)),
    ("Praise", re.compile(r"\b(love|great|nice|good|worked|works well|like this|clear|fast|helpful|effortless|easy)\b", re.I)),
]
_FOLLOW_UP = {"Problem": "What did you expect to happen instead?",
              "Idea": "What would that let you do that you can't do today?",
              "Question": "What were you trying to do when this came up?",
              "Praise": "What did you use for this before?",
              "Note": "Why does this matter for your work?"}


def kind_by_rules(text: str) -> str:
    t = text.strip()
    for kind, pat in _KIND_RULES:
        if pat.search(t):
            return kind
    return "Note"


def says_why(text: str) -> bool:
    return bool(re.search(r"\b(because|since|so that|so i|otherwise|which means|it cost|takes me)\b", text, re.I))


def _router(store: Store | None, router=None):
    if router is not None:
        return router
    from .ai.calls import default_router
    return default_router()


def _ask(job: str, prompt_id: str, values: dict, schema: dict, models: tuple[str, ...], *, store: Store | None,
         router=None, max_tokens: int = 2000, effort: str | None = "low") -> tuple[dict, str, float] | None:
    """One typed answer from the first model that gives a valid one, or None when models are off or all failed.
    Every attempt is logged by the router (project "", job as given)."""
    import jsonschema

    from .ai.prompts import load_prompt
    from .ai.providers import ModelError, ModelRequest, ModelUnavailable
    r = _router(store, router)
    if not r.ready:
        return None
    p = load_prompt(prompt_id)
    system, user = p.render(**values)
    req = ModelRequest(system=system, messages=[{"role": "user", "content": user}], max_tokens=max_tokens,
                       json_schema=schema, effort=effort)
    cost = 0.0
    for key in models:
        if key in r.not_enabled:
            continue
        try:
            resp = r.call(key, req, job=job, prompt=p.ref, store=store, project="")
        except ModelUnavailable:
            return None
        except ModelError:
            continue
        cost += resp.cost_usd
        try:
            jsonschema.validate(resp.json, schema)
        except jsonschema.ValidationError:
            continue
        return resp.json, key, cost
    return None


def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


NOTE_SCHEMA = _obj({"kind": {"type": "string", "enum": list(KINDS)}, "follow_up": {"type": "string"}})
REPORT_SCHEMA = _obj({
    "title": {"type": "string"}, "summary": {"type": "string"},
    "items": {"type": "array", "items": _obj({"kind": {"type": "string", "enum": list(KINDS)}, "text": {"type": "string"},
                                              "why": {"type": "string"}, "area": {"type": "string"}})},
    "quotes": {"type": "array", "items": {"type": "string"}}})
NEXT_SCHEMA = _obj({"say": {"type": "string"}, "topic": {"type": "string"}, "done": {"type": "boolean"}})


def classify(text: str, screen: dict | None = None, earlier: list[dict] | None = None, *, store: Store | None = None,
             router=None) -> dict:
    """A typed remark's kind and the one follow-up to ask ("" when the remark already says why)."""
    out = _ask("feedback_note", "feedback_note",
               {"screen": place(screen) or "not given", "text": text[:TEXT_LEN],
                "earlier": "\n".join(f"- [{i['kind']}] {i['text'][:200]}" for i in (earlier or [])[-6:]) or "None."},
               NOTE_SCHEMA, ("hydrogen", "opus"), store=store, router=router, max_tokens=300)
    if out:
        j, model, cost = out
        return {"kind": j["kind"], "follow_up": " ".join(j["follow_up"].split())[:200], "model": model, "cost_usd": cost}
    kind = kind_by_rules(text)
    return {"kind": kind, "follow_up": "" if says_why(text) else _FOLLOW_UP[kind], "model": None, "cost_usd": 0.0}


def _transcript(turns: list[dict], person: str) -> str:
    lines = []
    for t in turns:
        if (t.get("said") or "").strip():
            lines.append(f"Interviewer: {' '.join(t['said'].split())}")
        if (t.get("heard") or "").strip():
            lines.append(f"{person}: {' '.join(t['heard'].split())}")
    return "\n".join(lines)[:60000]


def interviewer_prompt(person: str, tool_note: str = "") -> tuple[str, str]:
    """The interviewer's instructions (system text, prompt ref), the same by voice and in writing."""
    from .ai.prompts import load_prompt
    p = load_prompt("feedback_interview")
    return p.render(person=person, opening=OPENING.format(person=person),
                    topics="\n".join(f"- {n}: {d}" for n, d in PHASES), tool_note=tool_note)[0], p.ref


def _playback(text: str, words: int = 45) -> str:
    """The rules' playback of a point: the person's own words, cut short."""
    w = " ".join(text.split()).split(" ")
    return " ".join(w[:words]).rstrip(" ,.;:") + ("…" if len(w) > words else "")


def next_question(turns: list[dict], person: str, *, store: Store | None = None, router=None) -> dict:
    """What the interviewer says next, in writing. turns: [{said, heard}] so far (said: the interviewer)."""
    if not turns:
        return {"say": OPENING.format(person=person), "topic": PHASE_NAMES[0], "done": False, "model": None}
    said = (turns[-1].get("said") or "").strip()
    last = (turns[-1].get("heard") or "").strip()
    invited = "here to gather your feedback" in said or said.endswith(NEXT_POINT) or not said
    if last and (DONE_WORDS.match(last) or (invited and NO_MORE.match(last))):
        return {"say": CLOSING, "topic": PHASE_NAMES[-1], "done": True, "model": None}
    out = _ask("feedback_interview", "feedback_next",
               {"interviewer": interviewer_prompt(person)[0], "topic_list": "\n".join(f"- {n}" for n in PHASE_NAMES),
                "transcript": _transcript(turns, person)},
               NEXT_SCHEMA, ("opus", "argon"), store=store, router=router, max_tokens=400)
    if out:
        j, model, _ = out
        topic = j["topic"] if j["topic"] in PHASE_NAMES else PHASE_NAMES[1]
        return {"say": " ".join(j["say"].split())[:600], "topic": topic, "done": bool(j["done"]), "model": model}
    # by rules, one point at a time: two open invitations to say more, a playback in their words, then the next point
    if said.startswith(CHECK):
        ok = YES_WORDS.match(last)
        return {"say": ("Good. " if ok else "Thanks, I've noted that the way you put it. ") + NEXT_POINT,
                "topic": PHASE_NAMES[3], "done": False, "model": None}
    if invited or said not in DIGS:
        return {"say": DIGS[0], "topic": PHASE_NAMES[1], "done": False, "model": None}
    if said == DIGS[0]:
        return {"say": DIGS[1], "topic": PHASE_NAMES[1], "done": False, "model": None}
    # the point began at the last invitation: play back what they said first
    start = max((i for i, t in enumerate(turns) if (t.get("said") or "") not in DIGS), default=0)
    first = next((t["heard"] for t in turns[start:] if (t.get("heard") or "").strip()), last)
    return {"say": f"{CHECK}“{_playback(first)}”.{CHECK_ASK}", "topic": PHASE_NAMES[2], "done": False, "model": None}


def write_up(turns: list[dict], person: str, *, store: Store | None = None, router=None) -> dict:
    """An interview's transcript as a report the person edits: title, summary, separate points, their own words."""
    heard = [" ".join(t["heard"].split()) for t in turns if (t.get("heard") or "").strip()]
    out = _ask("feedback_report", "feedback_report", {"person": person, "transcript": _transcript(turns, person)},
               REPORT_SCHEMA, ("opus", "argon"), store=store, router=router, max_tokens=4000) if heard else None
    said = " ".join(heard).lower()
    if out:
        j, model, cost = out
        quotes = [q for q in (" ".join(x.split()) for x in j["quotes"]) if q and q.lower().strip(" .\"“”") in said][:4]
        return {"title": j["title"].strip()[:160] or "Feedback interview", "summary": j["summary"].strip()[:1200],
                "items": [{"kind": i["kind"], "text": i["text"], "why": i["why"], "area": i["area"]} for i in j["items"][:12]
                          if i["text"].strip()], "quotes": quotes, "model": model, "cost_usd": cost}
    items = [{"kind": kind_by_rules(h), "text": h[:TEXT_LEN], "why": "", "area": ""} for h in heard
             if len(h.split()) >= 5 and not DONE_WORDS.match(h)]
    return {"title": "Feedback interview",
            "summary": f"{len(items)} answer{'' if len(items) == 1 else 's'} from the interview, as said. No model"
                       " wrote this up, so the points are your own sentences: tidy them before you send." if items else "",
            "items": items[:12], "quotes": [], "model": None, "cost_usd": 0.0}
