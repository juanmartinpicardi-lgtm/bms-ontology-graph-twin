"""Every model call goes through `Router.call`: pick the provider for the model, time it, price it, log it.

Each call is one row in `llm_calls` (CLAUDE.md §8: input, output, cost, latency), with the job, the prompt version,
token counts and whether it succeeded. A failed call is logged too (ok = 0, error), so a cost report never misses one.
Images and PDFs in the input are logged as a size and hash, not their bytes.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable

from ..db.store import Store
from .config import AIConfig, load_config
from .models import MODELS, Model, get_model
from .providers import (ModelError, ModelNotEnabled, ModelRequest, ModelResponse, ModelTimeout, ModelUnavailable,
                        NoModel, OnText, Provider, Scripted, VertexClaude, VertexGemini, VertexOpenAI,
                        not_enabled)

RETRIES_ON_TIMEOUT = 1  # a request that timed out (no answer seen, see providers.ModelTimeout) is tried once more

# Who wants to hear about each call as it ends: the setup's reading streams them to the browser, so a person sees which
# model each stage used, what it cost and how long it took (api/setup.py). Calls run in worker threads too, so this
# is a plain list under a lock, not a context variable.
_watchers: list[Callable[[dict], None]] = []
_watch_lock = threading.Lock()


@contextmanager
def watch(fn: Callable[[dict], None]):
    """Call `fn({project, job, model, model_key, cost_usd, latency_s, ok, error})` after every model call."""
    with _watch_lock:
        _watchers.append(fn)
    try:
        yield
    finally:
        with _watch_lock:
            _watchers.remove(fn)


def _tell(**call) -> None:
    with _watch_lock:
        fns = list(_watchers)
    for fn in fns:
        try:
            fn(call)
        except Exception:  # noqa: BLE001 - a watcher never breaks a call
            pass


def job_model(job_id: str, router: "Router | None" = None) -> str:
    """The model a job will try first, as people read it, or why no model runs ("rules only", "AI off")."""
    from .jobs import JOBS
    job = JOBS.get(job_id)
    if job is None or not job.default:
        return "rules only"
    router = router or default_router()
    if not router.ready:
        return "AI off: rules only"
    try:
        key = router.first_enabled(job.chain)
    except Exception:  # noqa: BLE001 - nothing enabled
        key = job.default
    return get_model(key).label.split(" (")[0]


def _redact(value: Any) -> Any:
    """Copy of a request with base64 payloads replaced by their size and hash."""
    if isinstance(value, dict):
        if value.get("type") == "base64" and isinstance(value.get("data"), str):
            data = value["data"]
            return {**value, "data": f"<{len(data)} b64 chars sha1={hashlib.sha1(data.encode()).hexdigest()[:10]}>"}
        return {k: _redact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


def request_log(req: ModelRequest) -> str:
    return json.dumps({"system": req.system, "messages": _redact(req.messages),
                       "tools": [t["name"] for t in req.tools], "json_schema": bool(req.json_schema),
                       "effort": req.effort}, default=str)


class Router:
    """Holds one provider per model family. Tests pass `providers` to replace them."""

    def __init__(self, config: AIConfig | None = None, providers: dict[str, Provider] | None = None):
        self.config = config or load_config()
        self._providers: dict[str, Provider] = dict(providers or {})
        self._given = bool(providers)  # tests hand in their providers: ready whatever the config says
        self.not_enabled: dict[str, str] = {}  # model key -> why, learnt from calls (404 / 403 from Vertex AI)
        self.learnt = False  # learn() has read the call log

    def learn(self, store: Store, days: int = 3) -> None:
        """Remember the models whose latest call in the last `days` answered "not enabled in this project", so a
        fresh process (a restart, a code reload) does not try them again first. A later successful call clears it."""
        by_id = {m.id: m.key for m in MODELS.values()}
        rows = store.conn.execute("SELECT model, ok, error FROM llm_calls WHERE created_at >= datetime('now', ?) "
                                  "ORDER BY id", (f"-{days} days",)).fetchall()
        latest = {r["model"]: r for r in rows if r["model"] in by_id}
        for model_id, r in latest.items():
            m = re.search(r"HTTP (\d{3}): (.*)", r["error"] or "", re.S)
            if not r["ok"] and m and not_enabled(m.group(1), m.group(2)):
                self.not_enabled.setdefault(by_id[model_id], r["error"])
        self.learnt = True

    def first_enabled(self, keys: list[str]) -> str:
        """The first of these models not known to be off for this project (the first one when all are)."""
        return next((k for k in keys if k not in self.not_enabled), keys[0])

    def pick_pair(self, keys: list[str]) -> list[str]:
        """Two models to vote (plan-delivery §6.8 item 3): the first enabled model of each family, in the order given
        (Claude and Gemini make different mistakes). When only one family answers on this project, its first two
        enabled models. Fewer than two enabled: what there is (the vote then degrades to one model's answer)."""
        on = [k for k in dict.fromkeys(keys) if k not in self.not_enabled and k in MODELS
              and (not self._given or MODELS[k].family in self._providers)]  # a test router: its providers only
        firsts: dict[str, str] = {}
        for k in on:
            firsts.setdefault(MODELS[k].family, k)
        pair = list(firsts.values())[:2]
        return pair if len(pair) == 2 else on[:2]

    @property
    def ready(self) -> bool:
        return self._given or self.config.ready

    def why_not_ready(self) -> str:
        return "" if self.ready else (self.config.why_off or "model calls are off")

    def provider(self, family: str) -> Provider:
        if family not in self._providers:
            if self._given:  # a test router never reaches the network: a family it was not given has no answer
                self._providers[family] = Scripted([])
            elif not self.config.ready:
                self._providers[family] = NoModel(self.why_not_ready())
            elif family == "claude":
                self._providers[family] = VertexClaude(self.config)
            elif family == "gemini":
                self._providers[family] = VertexGemini(self.config)
            elif family == "openai":
                self._providers[family] = VertexOpenAI(self.config)
            else:
                raise KeyError(f"no provider for model family {family!r}")
        return self._providers[family]

    def call(self, model: str | Model, req: ModelRequest, *, job: str, prompt: str = "", store: Store | None = None,
             project: str = "", revision: int = 0, on_text: OnText = None) -> ModelResponse:
        """Call one model once. Raises ModelUnavailable (nothing was called) or ModelError (logged as failed)."""
        m = get_model(model) if isinstance(model, str) else model
        provider = self.provider(m.family)
        for attempt in range(1 + RETRIES_ON_TIMEOUT):
            t0 = time.perf_counter()
            try:
                resp = provider.complete(m, req, on_text)
                self.not_enabled.pop(m.key, None)  # enabled since (e.g. turned on in Model Garden)
                break
            except ModelUnavailable:
                raise
            except Exception as e:
                if isinstance(e, ModelNotEnabled):
                    self.not_enabled[m.key] = str(e)
                if store is not None:  # every attempt is logged, the timed-out one too
                    store.log_llm_call(project, revision, provider.name, m.id, request_log(req), None, 0.0,
                                       round(time.perf_counter() - t0, 3), job=job, prompt=prompt, ok=False,
                                       error=str(e)[:2000])
                _tell(project=project, job=job, model=m.label.split(" (")[0], model_key=m.key, cost_usd=0.0,
                      latency_s=round(time.perf_counter() - t0, 3), ok=False, error=str(e)[:300])
                if isinstance(e, ModelTimeout) and attempt < RETRIES_ON_TIMEOUT:
                    continue
                raise e if isinstance(e, ModelError) else ModelError(f"{m.label}: {e}") from e
        resp.latency_s = round(time.perf_counter() - t0, 3)
        resp.cost_usd = m.cost(resp.input_tokens, resp.output_tokens, resp.cache_read, resp.cache_write)
        resp.provider = provider.name
        error = None
        if resp.stop_reason == "refusal":
            error = f"{m.label} declined the request"
        elif resp.stop_reason == "max_tokens":
            error = f"{m.label} hit max_tokens ({req.max_tokens}); the answer is cut off"
        elif req.json_schema and resp.json is None:
            try:
                resp.json = parse_json(resp.text)
            except ModelError as e:
                error = str(e)
        if store is not None:
            resp.call_id = store.log_llm_call(
                project, revision, provider.name, m.id, request_log(req), json.dumps(resp.content, default=str),
                resp.cost_usd, resp.latency_s, job=job, prompt=prompt,
                input_tokens=resp.input_tokens + resp.cache_write, output_tokens=resp.output_tokens,
                cached_tokens=resp.cache_read, ok=error is None, error=error)
        _tell(project=project, job=job, model=m.label.split(" (")[0], model_key=m.key, cost_usd=resp.cost_usd,
              latency_s=resp.latency_s, ok=error is None, error=error)
        if error:
            raise ModelError(error)
        return resp


def parse_json(text: str) -> Any:
    """The JSON object in a model's text answer (tolerates a ```json fence around it)."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    try:
        return json.loads(t)
    except json.JSONDecodeError as e:
        i, j = t.find("{"), t.rfind("}")  # a JSON object with a sentence around it (schema asked in the prompt)
        if 0 <= i < j:
            try:
                return json.loads(t[i:j + 1])
            except json.JSONDecodeError:
                pass
        raise ModelError(f"output is not valid JSON: {e}") from e


_default: Router | None = None
_pinned = False


def default_router() -> Router:
    """The app's router, rebuilt when the config changes (e.g. secrets saved while the server runs)."""
    global _default
    if _pinned and _default is not None:
        return _default
    cfg = load_config()
    if _default is None or _default.config is not cfg:
        _default = Router(cfg)
    return _default


def set_default_router(router: Router | None) -> None:
    """Use this router everywhere (tests), or None to go back to the one built from the config."""
    global _default, _pinned
    _default, _pinned = router, router is not None
