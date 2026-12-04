"""Feedback from testers, in the React app (feedback.py does the work; this carries it).

A person sees and changes only their own feedback. The inbox is the admin's: with the Firebase login, the one admin
(auth_firebase.is_admin); on a local run without a login, the person at the keyboard. No email is sent: a reply and
a point's status show on the person's Feedback page.

Mine:
    GET    /api/feedback                        my drafts and what I sent, newest first; whether I see the inbox
    POST   /api/feedback                        {how: mode | interview | files, title?} -> a new draft
    GET    /api/feedback/{id}                   one of mine (the admin: anyone's sent one)
    PATCH  /api/feedback/{id}                   {title?, summary?, items?, quotes?}: edit a draft (the report)
    DELETE /api/feedback/{id}                   a draft is deleted; a sent one is withdrawn while no point was picked up
    POST   /api/feedback/{id}/notes             {text, screen?, pin?, kind?, why?, via?, ask?}: a note made in feedback
                                                mode, kept with its screen. ask (default true): a model says its kind
                                                and the one follow-up to ask
    PATCH  /api/feedback/{id}/notes/{nid}       {text?, kind?, why?}
    DELETE /api/feedback/{id}/notes/{nid}
    POST   /api/feedback/{id}/files             multipart `files`: any file, up to 25 MB each, 10 per feedback
    GET    /api/feedback/{id}/files/{fid}       download (always as an attachment)
    DELETE /api/feedback/{id}/files/{fid}
    POST   /api/feedback/{id}/send              the draft goes to the product team
    POST   /api/feedback/{id}/comments          {text}: one more line on something already sent
The interview:
    GET    /api/feedback/live?kind=interview|mode   a Gemini Live session's token, endpoints, voice and instructions:
                                                the interviewer (no tools but next_topic) or feedback mode's
                                                note-taker (keep_note, add_why). The browser talks to Live directly;
                                                the audio never reaches this server
    POST   /api/feedback/interview/next         {turns: [{said, heard}]} -> what the interviewer says next, in writing
    POST   /api/feedback/interview/report       {turns, seconds} -> a draft, written up from the transcript
The inbox (admin):
    GET    /api/feedback/inbox                  everything sent, newest first, with the counts by status
    POST   /api/feedback/{id}/status            {status, item?}: where a point stands (or the files, when no points)
    POST   /api/feedback/{id}/seen              every New point becomes Seen
    POST   /api/feedback/{id}/reply             {text}: the product team's reply
"""
from __future__ import annotations

import mimetypes
import re
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import feedback as fbk
from ..db.blobs import get_blobs
from ..db.store import Store
from .auth import User, current_user, mode
from .deps import store

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


def is_admin(user: User) -> bool:
    """Who reads everyone's feedback: the admin (Firebase login), or the person at the keyboard on a local run."""
    return user.admin if mode() == "firebase" else mode() == "dev"


def inbox_user(user: User = Depends(current_user)) -> User:
    if not is_admin(user):
        raise HTTPException(403, "Only the admin sees everyone's feedback.")
    return user


def _router(request: Request):
    from .agent import get_router
    return getattr(request.app.state, "agent_router", None) or get_router(request.app.state.db)


def _mine(s: Store, fid: str, user: User, *, draft: bool | None = None, admin_ok: bool = False) -> dict:
    doc = fbk.get(s, fid)
    owner = doc is not None and doc["person"] == user.email
    if doc is None or doc["status"] == "withdrawn" or not (owner or (admin_ok and is_admin(user) and doc["status"] == "sent")):
        raise HTTPException(404, "No such feedback.")
    if draft is True and doc["status"] != "draft":
        raise HTTPException(409, "This was already sent, so it can't change. Add a comment instead.")
    if draft is False and doc["status"] != "sent":
        raise HTTPException(409, "This is still a draft.")
    return doc


def _out(doc: dict, user: User) -> dict:
    return {**doc, "title": doc["title"] or fbk.default_title(doc), "mine": doc["person"] == user.email,
            "how_words": fbk.HOWS[doc["how"]],
            "items": [{**i, "place": fbk.place(i.get("screen")) or i.get("area", "")} for i in doc["items"]],
            "files": [{k: f[k] for k in ("id", "name", "size", "type", "at")} for f in doc["files"]]}


# ---------------------------------------------------------------- mine

class New(BaseModel):
    how: str = "mode"
    title: str = ""


@router.get("")
def my_feedback(s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    admin = is_admin(user)
    new = sum(1 for d in fbk.inbox(s) if "New" in fbk.states(d)) if admin else 0
    return {"mine": [fbk.summary(d) for d in fbk.mine(s, user.email)], "admin": admin, "new": new,
            "kinds": list(fbk.KINDS), "statuses": list(fbk.STATUSES)}


@router.post("")
def new_feedback(b: New, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    if b.how not in fbk.HOWS:
        raise HTTPException(422, f"how is one of: {', '.join(fbk.HOWS)}")
    return _out(fbk.create(s, user.email, user.name, b.how, b.title), user)


@router.get("/inbox")
def the_inbox(s: Store = Depends(store), user: User = Depends(inbox_user)) -> dict:
    docs = fbk.inbox(s)
    every = [st for d in docs for st in fbk.states(d)]
    return {"feedback": [fbk.summary(d) for d in docs], "counts": {st: every.count(st) for st in fbk.STATUSES},
            "statuses": list(fbk.STATUSES)}


# the interview ----------------------------------------------------------------------------------------------------

class Turn(BaseModel):
    said: str = ""
    heard: str = ""


class Turns(BaseModel):
    turns: list[Turn] = Field(default_factory=list)
    seconds: float = 0.0


NEXT_TOPIC = {"name": "next_topic", "description": "Call this, without saying so, each time you move to a new subject of the interview.",
              "parametersJsonSchema": {"type": "object", "properties": {"topic": {"type": "string", "enum": [t for t, _, _ in fbk.TOPICS]}},
                                       "required": ["topic"]}}
KEEP_NOTE = {"name": "keep_note", "description": "Keep one remark the person made about the app, with the screen they are on.",
             "parametersJsonSchema": {"type": "object", "properties": {
                 "text": {"type": "string", "description": "The remark, in their words, tidied into one or two sentences."},
                 "kind": {"type": "string", "enum": list(fbk.KINDS)}}, "required": ["text", "kind"]}}
ADD_WHY = {"name": "add_why", "description": "Add the reason the person gave to a note already kept.",
           "parametersJsonSchema": {"type": "object", "properties": {
               "note": {"type": "integer", "description": "The note's number, as keep_note returned it."},
               "why": {"type": "string", "description": "Their reason, in one sentence."}}, "required": ["note", "why"]}}


@router.get("/live")
def live(request: Request, kind: str = "interview", user: User = Depends(current_user)) -> dict:
    """The Live session for interview mode or for feedback mode's note-taker: as the agent's (api/actions.py live),
    with its own instructions and only the tools above."""
    from ..ai.models import LIVE, LIVE_LANGUAGE, LIVE_VOICE
    from ..ai.prompts import load_prompt
    from .actions import live_regions, mint_token, ws_url
    if kind not in ("interview", "mode"):
        raise HTTPException(422, "kind is interview or mode")
    r = _router(request)
    if not r.ready:
        raise HTTPException(503, r.why_not_ready())
    try:
        tok = (getattr(request.app.state, "live_token", None) or mint_token)(r.config)
    except Exception as e:  # noqa: BLE001 - no credentials here: say why; typing still works
        raise HTTPException(503, f"Could not mint a voice token: {e}") from e
    first = user.name.split(",")[1].strip() if "," in user.name else user.name.split(" ")[0]
    if kind == "interview":
        system, ref = fbk.interviewer_prompt(first, "\nEach time you move to a new subject, call next_topic with its name. Never say that you do.")
        tools = [NEXT_TOPIC]
    else:
        p = load_prompt("feedback_mode")
        system, ref, tools = p.render(person=first)[0], p.ref, [KEEP_NOTE, ADD_WHY]
    regions = live_regions(r.config)
    return {"model": LIVE.id, "label": LIVE.label, "project_id": r.config.project, "regions": regions,
            "endpoints": [{"region": g, "url": ws_url(g),
                           "model": f"projects/{r.config.project}/locations/{g}/publishers/google/models/{LIVE.id}"}
                          for g in regions],
            "token": tok["token"], "expires_at": tok["expires_at"], "token_kind": tok["kind"],
            "system": system, "prompt": ref, "voice": LIVE_VOICE, "language": LIVE_LANGUAGE, "tools": tools,
            "topics": [t for t, _, _ in fbk.TOPICS],
            "price": {"in_per_m": LIVE.price_in, "out_per_m": LIVE.price_out}}


@router.post("/interview/next")
def interview_next(b: Turns, request: Request, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    first = user.name.split(",")[1].strip() if "," in user.name else user.name.split(" ")[0]
    out = fbk.next_question([t.model_dump() for t in b.turns][-60:], first, store=s, router=_router(request))
    return {**out, "topics": [t for t, _, _ in fbk.TOPICS]}


@router.post("/interview/report")
def interview_report(b: Turns, request: Request, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    """The transcript, written up as a draft the person edits before sending. The audio never reached the server."""
    turns = [t.model_dump() for t in b.turns if t.said.strip() or t.heard.strip()]
    if not any(t["heard"].strip() for t in turns):
        raise HTTPException(422, "Nothing was said, so nothing was written.")
    first = user.name.split(",")[1].strip() if "," in user.name else user.name.split(" ")[0]
    rep = fbk.write_up(turns, first, store=s, router=_router(request))
    doc = fbk.create(s, user.email, user.name, "interview", rep["title"])
    doc["summary"], doc["quotes"], doc["seconds"] = rep["summary"], rep["quotes"], round(b.seconds)
    doc["items"] = [fbk.clean_item({**i, "via": "interview"}) for i in rep["items"]]
    return {**_out(fbk.save(s, doc), user), "written_by": rep["model"]}


# one feedback -----------------------------------------------------------------------------------------------------

class Edit(BaseModel):
    title: str | None = None
    summary: str | None = None
    items: list[dict] | None = None
    quotes: list[str] | None = None


class Note(BaseModel):
    text: str
    screen: dict | None = None
    pin: dict | None = None
    kind: str | None = None
    why: str = ""
    via: str = "text"
    ask: bool = True


class NoteEdit(BaseModel):
    text: str | None = None
    kind: str | None = None
    why: str | None = None


class Text(BaseModel):
    text: str


class Status(BaseModel):
    status: str
    item: str | None = None


@router.get("/{fid}")
def one(fid: str, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    return _out(_mine(s, fid, user, admin_ok=True), user)


@router.patch("/{fid}")
def edit(fid: str, b: Edit, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    doc = _mine(s, fid, user, draft=True)
    if b.title is not None:
        doc["title"] = " ".join(b.title.split())[:160]
    if b.summary is not None:
        doc["summary"] = b.summary.strip()[:4000]
    if b.quotes is not None:
        doc["quotes"] = [" ".join(q.split())[:600] for q in b.quotes if q.strip()][:8]
    if b.items is not None:  # the report as edited: kept points keep their screen; new ones are the person's own
        old = {i["id"]: i for i in doc["items"]}
        items = [fbk.clean_item(raw, old.get(str(raw.get("id")))) if str(raw.get("id")) in old
                 else fbk.clean_item({**raw, "id": None, "via": "added", "screen": None, "pin": None})
                 for raw in b.items[:fbk.MAX_ITEMS] if isinstance(raw, dict)]
        doc["items"] = [i for i in items if i["text"]]
    return _out(fbk.save(s, doc), user)


@router.delete("/{fid}")
def remove(fid: str, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    doc = _mine(s, fid, user)
    if doc["status"] == "draft":
        for f in doc["files"]:
            get_blobs().delete(f["key"])
        fbk.delete(s, fid)
        return {"ok": True, "deleted": True}
    if any(st != "New" for st in fbk.states(doc)) or doc.get("reply"):
        raise HTTPException(409, "The product team already picked this up, so it can't be withdrawn. Add a comment instead.")
    doc["status"] = "withdrawn"
    fbk.save(s, doc)
    return {"ok": True, "withdrawn": True}


@router.post("/{fid}/notes")
def add_note(fid: str, b: Note, request: Request, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    doc = _mine(s, fid, user, draft=True)
    text = " ".join(b.text.split())
    if not text:
        raise HTTPException(422, "Say or type the note first.")
    if len(doc["items"]) >= fbk.MAX_ITEMS:
        raise HTTPException(409, f"That is {fbk.MAX_ITEMS} notes. Finish and send this one, then start another.")
    item = fbk.clean_item({"text": text, "kind": b.kind, "why": b.why, "screen": b.screen, "pin": b.pin, "via": b.via})
    by = None
    if b.ask and b.kind not in fbk.KINDS:
        got = fbk.classify(text, item["screen"], doc["items"], store=s, router=_router(request))
        item["kind"], item["follow_up"], by = got["kind"], got["follow_up"], got["model"]
    elif b.kind not in fbk.KINDS:
        item["kind"] = fbk.kind_by_rules(text)
    doc["items"].append(item)
    doc = fbk.save(s, doc)
    return {"note": {**item, "place": fbk.place(item["screen"])}, "n": len(doc["items"]), "asked_by": by}


def _note(doc: dict, nid: str) -> dict:
    for i in doc["items"]:
        if i["id"] == nid:
            return i
    raise HTTPException(404, "No such note.")


@router.patch("/{fid}/notes/{nid}")
def edit_note(fid: str, nid: str, b: NoteEdit, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    doc = _mine(s, fid, user, draft=True)
    i = _note(doc, nid)
    i.update(fbk.clean_item({k: v for k, v in b.model_dump().items() if v is not None}, i))
    fbk.save(s, doc)
    return {"note": {**i, "place": fbk.place(i["screen"])}}


@router.delete("/{fid}/notes/{nid}")
def drop_note(fid: str, nid: str, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    doc = _mine(s, fid, user, draft=True)
    doc["items"].remove(_note(doc, nid))
    fbk.save(s, doc)
    return {"ok": True}


def _safe_name(name: str) -> str:
    base = re.sub(r"[^\w.\- ()]+", "_", (name or "file").replace("\\", "/").split("/")[-1]).strip(" .") or "file"
    return base[:120]


@router.post("/{fid}/files")
def add_files(fid: str, files: list[UploadFile] = File(...), s: Store = Depends(store),
              user: User = Depends(current_user)) -> dict:
    """Any file. Its bytes are kept untouched (a bucket on GCP, the disk otherwise) and only ever sent back as a
    download; nothing here reads or runs it."""
    doc = _mine(s, fid, user, draft=True)
    if len(doc["files"]) + len(files) > fbk.MAX_FILES:
        raise HTTPException(409, f"Up to {fbk.MAX_FILES} files per feedback.")
    for f in files:
        data = f.file.read(fbk.MAX_FILE_BYTES + 1)
        if len(data) > fbk.MAX_FILE_BYTES:
            raise HTTPException(413, f"{f.filename} is over {fbk.MAX_FILE_BYTES // (1024 * 1024)} MB.")
        if not data:
            raise HTTPException(422, f"{f.filename} is empty.")
        name, file_id = _safe_name(f.filename or ""), fbk.new_id("f")
        key = f"feedback/{fid}/{file_id}-{name}"
        get_blobs().put(key, data, f.content_type)
        doc["files"].append({"id": file_id, "name": name, "size": len(data), "at": fbk.now_iso(), "key": key,
                             "type": f.content_type or mimetypes.guess_type(name)[0] or "application/octet-stream"})
    return _out(fbk.save(s, doc), user)


def _file(doc: dict, file_id: str) -> dict:
    for f in doc["files"]:
        if f["id"] == file_id:
            return f
    raise HTTPException(404, "No such file.")


@router.get("/{fid}/files/{file_id}")
def get_file(fid: str, file_id: str, s: Store = Depends(store), user: User = Depends(current_user)) -> Response:
    f = _file(_mine(s, fid, user, admin_ok=True), file_id)
    data = get_blobs().get(f["key"])
    if data is None:
        raise HTTPException(404, "The file is no longer kept.")
    # always a download with a neutral type: a file from a tester is never shown or run inside the app's own page
    return Response(data, media_type="application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f['name'])}", "X-Content-Type-Options": "nosniff"})


@router.delete("/{fid}/files/{file_id}")
def drop_file(fid: str, file_id: str, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    doc = _mine(s, fid, user, draft=True)
    f = _file(doc, file_id)
    get_blobs().delete(f["key"])
    doc["files"].remove(f)
    return _out(fbk.save(s, doc), user)


@router.post("/{fid}/send")
def send(fid: str, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    doc = _mine(s, fid, user, draft=True)
    if not doc["items"] and not doc["files"] and not doc["summary"].strip():
        raise HTTPException(422, "There is nothing in it yet: add a point, a line or a file.")
    doc["status"], doc["sent_at"] = "sent", fbk.now_iso()
    doc["title"] = doc["title"] or fbk.default_title(doc)
    for i in doc["items"]:
        i["status"] = "New"
    doc["files_status"] = "New"
    return _out(fbk.save(s, doc), user)


@router.post("/{fid}/comments")
def comment(fid: str, b: Text, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    doc = _mine(s, fid, user, draft=False)
    text = b.text.strip()[:fbk.TEXT_LEN]
    if not text:
        raise HTTPException(422, "Write the comment first.")
    doc["comments"] = [*doc["comments"], {"text": text, "at": fbk.now_iso()}][-30:]
    return _out(fbk.save(s, doc), user)


# the inbox --------------------------------------------------------------------------------------------------------

def _sent(s: Store, fid: str) -> dict:
    doc = fbk.get(s, fid)
    if doc is None or doc["status"] != "sent":
        raise HTTPException(404, "No such feedback in the inbox.")
    return doc


@router.post("/{fid}/status")
def set_status(fid: str, b: Status, s: Store = Depends(store), user: User = Depends(inbox_user)) -> dict:
    if b.status not in fbk.STATUSES:
        raise HTTPException(422, f"status is one of: {', '.join(fbk.STATUSES)}")
    doc = _sent(s, fid)
    if b.item:
        _note(doc, b.item)["status"] = b.status
    elif doc["items"]:
        raise HTTPException(422, "Say which point.")
    else:
        doc["files_status"] = b.status
    return _out(fbk.save(s, doc), user)


@router.post("/{fid}/seen")
def seen(fid: str, s: Store = Depends(store), user: User = Depends(inbox_user)) -> dict:
    doc = _sent(s, fid)
    for i in doc["items"]:
        if i.get("status", "New") == "New":
            i["status"] = "Seen"
    if not doc["items"] and doc.get("files_status", "New") == "New":
        doc["files_status"] = "Seen"
    return _out(fbk.save(s, doc), user)


@router.post("/{fid}/reply")
def reply(fid: str, b: Text, s: Store = Depends(store), user: User = Depends(inbox_user)) -> dict:
    doc = _sent(s, fid)
    text = b.text.strip()[:fbk.TEXT_LEN]
    doc["reply"] = {"text": text, "by": user.name, "at": fbk.now_iso()} if text else None
    return _out(fbk.save(s, doc), user)
