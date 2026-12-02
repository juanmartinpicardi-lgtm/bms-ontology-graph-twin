"""Agent actions and voice (plan-delivery D4): what the dock needs to drive the screen, propose edits and talk.

    GET  /api/agent/live                           a voice session: short-lived token, endpoints, model, the system
                                                   instruction and the tools (Gemini Live function declarations)
    POST /api/agent/live/log                       a voice session's usage, cost and latencies -> llm_calls (agent_voice_live)
    POST /api/agent/tool                           {name, args, project, heard, via} the voice model's server tools:
                                                   read the graph (find_nodes, describe...), propose_*, decide_proposal
    GET  /api/projects/{site}/{input}/resolve?q=&kind=     a spoken name -> nodes (the screen actions' fallback);
                                                           `ambiguous` when one was meant and several fit
    GET  /api/projects/{site}/{input}/proposals?status=    edit proposals (proposals.py); waiting ones by default
    POST /api/projects/{site}/{input}/proposals/{id}/decide  {decision: confirm|reject, via: click|voice|text, heard}

The browser talks to Gemini Live directly (a WebSocket to Vertex AI) with the token from GET /api/agent/live, so audio
never passes through this server. The token: an access token for a service account that can only call Vertex AI,
minted for LIVE_TOKEN_TTL_S when PM_LIVE_TOKEN_SA names one (production); otherwise the server's own Application
Default Credentials' token, which lives at most an hour (local development). Either way it is cut to the session.
"""
from __future__ import annotations

import json
import os
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import proposals as pr
from ..agent import actions
from ..agent_tools import TOOLS, MEMORY_TOOLS
from ..ai.models import LIVE, LIVE_LANGUAGE, LIVE_REGION_DEFAULT, LIVE_REGION_FALLBACK, LIVE_VOICE
from ..ai.prompts import load_prompt
from ..db.store import Store
from ..projects import list_projects
from .auth import User, current_user
from .deps import changed, graph_tools, knowledge_model, project_id, require_project, store

router = APIRouter(tags=["agent actions"])

LIVE_TOKEN_TTL_S = int(os.environ.get("PM_LIVE_TOKEN_TTL_S", "900"))
# lookups the voice model may do itself (read_sequence: "what is the sequence of this VAV?" is this project's own
# sequence, read from its documents, not a general answer)
VOICE_READ_TOOLS = ("find_nodes", "describe", "upstream", "downstream", "behaviour", "read_sequence")
_token_cache: dict = {}
_token_lock = threading.Lock()


def live_regions(config) -> list[str]:
    first = os.environ.get("PM_LIVE_REGION") or (config.regions.get("live") if config else None) or LIVE_REGION_DEFAULT
    return list(dict.fromkeys([first, LIVE_REGION_FALLBACK]))


def ws_url(region: str) -> str:
    host = "aiplatform.googleapis.com" if region == "global" else (
        f"aiplatform.{region}.rep.googleapis.com" if region in ("us", "eu") else f"{region}-aiplatform.googleapis.com")
    return f"wss://{host}/ws/google.cloud.aiplatform.v1.LlmBidiService/BidiGenerateContent"


def mint_token(config) -> dict:
    """{token, expires_at, kind}. Cached until five minutes before it expires."""
    with _token_lock:
        hit = _token_cache.get("t")
        if hit and hit["expires_at"] - time.time() > 300:
            return hit
    import google.auth
    import google.auth.transport.requests
    scopes = ["https://www.googleapis.com/auth/cloud-platform"]
    sa = os.environ.get("PM_LIVE_TOKEN_SA")
    base = getattr(config, "credentials", None)
    if base is None:
        base, _ = google.auth.default(scopes=scopes)
    if sa:
        from google.auth import impersonated_credentials
        creds = impersonated_credentials.Credentials(source_credentials=base, target_principal=sa,
                                                     target_scopes=scopes, lifetime=LIVE_TOKEN_TTL_S)
        kind = f"service account {sa}, {LIVE_TOKEN_TTL_S} s"
    else:
        creds = base.with_scopes(scopes) if hasattr(base, "with_scopes") and getattr(base, "requires_scopes", False) \
            else base
        kind = "server credentials (local development: at most 1 h)"
    creds.refresh(google.auth.transport.requests.Request())
    exp = creds.expiry.timestamp() if getattr(creds, "expiry", None) else time.time() + 3000
    if creds.expiry is not None and creds.expiry.tzinfo is None:  # google-auth keeps naive UTC
        import calendar
        exp = calendar.timegm(creds.expiry.timetuple())
    out = {"token": creds.token, "expires_at": exp, "kind": kind}
    with _token_lock:
        _token_cache["t"] = out
    return out


def voice_tools(project_open: bool) -> list[dict]:
    reads = [t for t in TOOLS if t["name"] in VOICE_READ_TOOLS] if project_open else []
    return actions.SCREEN_TOOLS + (actions.PROPOSE_TOOLS if project_open else []) + actions.VOICE_TOOLS + reads


@router.get("/api/agent/live")
def live(request: Request, project: str | None = None, user: User = Depends(current_user)) -> dict:
    from .agent import get_router
    r = getattr(request.app.state, "agent_router", None) or get_router(request.app.state.db)
    if not r.ready:
        raise HTTPException(503, r.why_not_ready())
    s = Store(request.app.state.db)
    try:
        open_ = bool(project and project in list_projects(s))
    finally:
        s.conn.close()
    try:
        tok = (getattr(request.app.state, "live_token", None) or mint_token)(r.config)
    except Exception as e:  # noqa: BLE001 - no credentials here: say why, the dock keeps text
        raise HTTPException(503, f"Could not mint a voice token: {e}") from e
    p = load_prompt("agent_voice")
    regions = live_regions(r.config)
    return {"model": LIVE.id, "label": LIVE.label, "project_id": r.config.project, "regions": regions,
            "endpoints": [{"region": g, "url": ws_url(g),
                           "model": f"projects/{r.config.project}/locations/{g}/publishers/google/models/{LIVE.id}"}
                          for g in regions],
            "token": tok["token"], "expires_at": tok["expires_at"], "token_kind": tok["kind"],
            "system": p.render()[0], "prompt": p.ref, "voice": LIVE_VOICE, "language": LIVE_LANGUAGE,
            "tools": actions.live_declarations(voice_tools(open_)),
            "price": {"in_per_m": LIVE.price_in, "out_per_m": LIVE.price_out}}


class LiveLog(BaseModel):
    project: str = ""
    region: str = ""
    mode: str = "call"                       # call | push
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    turns: list[dict] = Field(default_factory=list)   # {heard, said, tools: [{name, args, ok, ms}], latency_ms}
    error: str | None = None
    prompt: str = ""
    screen_notes: int = 0                    # how many fresh pictures of the screen the call got (voice-and-actions.md §10)
    reconnects: int = 0                      # long calls resume on a fresh token without losing the conversation


@router.post("/api/agent/live/log")
def live_log(log: LiveLog, request: Request, user: User = Depends(current_user)) -> dict:
    """One voice session, logged like every model call: input (what was heard, the tools), output (what was said),
    cost and time. Audio is never stored (spec-agent §9)."""
    s = Store(request.app.state.db)
    try:
        cost = LIVE.cost(log.input_tokens, log.output_tokens)
        lat = [t["latency_ms"] for t in log.turns if t.get("latency_ms") is not None]
        call_id = s.log_llm_call(
            log.project, 0, "vertex-live", LIVE.id,
            json.dumps({"mode": log.mode, "region": log.region, "heard": [t.get("heard", "") for t in log.turns],
                        "audio": "not stored", "by": user.email, "screen_notes": log.screen_notes,
                        "reconnects": log.reconnects}),
            json.dumps({"said": [t.get("said", "") for t in log.turns],
                        "tools": [x for t in log.turns for x in t.get("tools", [])], "latency_ms": lat}, default=str),
            cost, round(log.seconds, 2), job="agent_voice_live", prompt=log.prompt or None,
            input_tokens=log.input_tokens, output_tokens=log.output_tokens, ok=log.error is None, error=log.error)
        heard = [t.get("heard", "") for t in log.turns if t.get("heard")]
        if heard:  # the transcript (not the audio) in the person's journal, when they agreed (journal.py)
            from .. import journal
            journal.record(s, "agent", user.email, f"Voice: {heard[0][:160]}",
                           {"mode": log.mode, "turns": log.turns[:100], "cost_usd": cost, "latency_ms": lat},
                           project=log.project, action="voice")
    finally:
        s.conn.close()
    return {"call_id": call_id, "cost_usd": cost}


class ToolCall(BaseModel):
    name: str
    args: dict = Field(default_factory=dict)
    project: str | None = None
    heard: str = ""          # the person's last words (a confirmation must be a clear yes)
    via: str = "voice"       # voice | text
    chat_id: str = ""


@router.post("/api/agent/tool")
def tool(c: ToolCall, request: Request, user: User = Depends(current_user)) -> dict:
    """One server-side tool call for the voice model (the browser runs the screen tools itself)."""
    t0 = time.perf_counter()
    s = Store(request.app.state.db)
    try:
        project = c.project if c.project and c.project in list_projects(s) else None
        tools = None
        if project:
            try:
                tools = graph_tools(request, s, project)
            except Exception:  # noqa: BLE001
                tools = None
        km = knowledge_model()
        if c.name in actions.PROPOSE_NAMES:
            out = actions.propose(s, km, tools, project or "", c.name, c.args, person=user.email,
                                  source="voice" if c.via == "voice" else "agent", source_ref=c.chat_id, heard=c.heard)
            if "decided" in out and out["decided"]["status"] == "confirmed":
                changed(request)
        elif c.name in actions.SCREEN_NAMES:
            out = actions.screen_action(c.name, c.args, tools, km)
        elif c.name in VOICE_READ_TOOLS or c.name in {t["name"] for t in MEMORY_TOOLS}:
            if c.name in VOICE_READ_TOOLS and tools is None:
                out = {"error": "open a project first"}
            else:
                from ..agent.chat import Agent
                out = Agent(None, tools=tools, store=s, project=project, person=user.email)._run_tool(c.name, c.args)
        else:
            raise HTTPException(404, f"No tool {c.name} here")
    finally:
        s.conn.close()
    return {"result": out, "ms": round((time.perf_counter() - t0) * 1000)}


@router.get("/api/projects/{site}/{input}/resolve")
def resolve(site: str, input: str, q: str, request: Request, kind: str = "equipment",
            s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    tools = graph_tools(request, s, p)
    km = knowledge_model()
    try:
        nodes = pr.resolve(tools, km, q, kind, many=True)
        # "the chiller" when there are three: the dock asks which (never a silent guess); "the chillers": all three
        ambiguous = False
        if len(nodes) > 1:
            try:
                pr.resolve(tools, km, q, kind, many=False)
            except pr.ProposalError:
                ambiguous = True
        return {"nodes": nodes, "exact": len(nodes) == 1, "ambiguous": ambiguous}
    except pr.ProposalError as e:
        return {"nodes": e.candidates, "exact": False, "why": str(e)}


@router.get("/api/projects/{site}/{input}/proposals")
def proposals(site: str, input: str, status: str = "proposed", s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    rows = pr.listing(s, p, None if status == "all" else status)
    return {"proposals": [actions.card(r) for r in rows], "total": len(rows)}


class Decide(BaseModel):
    decision: str
    via: str = "click"
    heard: str = ""


@router.post("/api/projects/{site}/{input}/proposals/{pid}/decide")
def decide(site: str, input: str, pid: str, d: Decide, request: Request, s: Store = Depends(store),
           user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    try:
        out = pr.decide(s, knowledge_model(), p, pid, d.decision, user.email, via=d.via, heard=d.heard)
    except pr.ProposalError as e:
        raise HTTPException(422, str(e)) from e
    if out["status"] == "confirmed":
        changed(request)
    return {"proposal": actions.card(out), "applied": out.get("applied", [])}
