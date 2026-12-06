"""Provider layer: prompts, routing, logging, escalation, typed JSON and the provider adapters, with no network."""

import json
import sqlite3
from types import SimpleNamespace

import pytest

from projectmodel.ai import ModelError, ModelRequest, ModelResponse, ModelUnavailable, Router, Scripted, run_job
from projectmodel.ai.config import AIConfig, load_config
from projectmodel.ai.jobs import JOBS
from projectmodel.ai.models import MODELS, get_model
from projectmodel.ai.prompts import all_prompts, load_prompt
from projectmodel.ai.providers import VertexClaude, VertexGemini
from projectmodel.db.store import Store
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.llm import JobClassifier, class_definition, get_provider
from projectmodel.mapper.pipeline import Mapper
from projectmodel.records import RawRecord

READY = AIConfig(project="test-project")


def router(*answers, family="claude"):
    return Router(READY, providers={family: Scripted(list(answers))})


def point_values(candidates=("Zone_Air_Temperature_Sensor", "Discharge_Air_Temperature_Sensor")):
    return {"name": "ZN-T", "path": "Floor 2/VAV-2-14", "equipment_class": "VAV",
            "candidates": "\n".join(f"- {c}" for c in candidates), "candidate_list": list(candidates)}


def answer(cls, conf=0.9):
    return json.dumps({"class": cls, "confidence": conf, "why": "ZN-T is a zone temperature"})


# models, config, prompts -----------------------------------------------------------------------------------------

def test_cost_counts_cache_reads_and_writes_at_their_rates():
    opus = get_model("opus")
    assert opus.cost(1_000_000, 0) == 4.0
    assert opus.cost(0, 1_000_000) == 20.0
    assert opus.cost(0, 0, cache_read=1_000_000) == 0.2
    assert opus.cost(0, 0, cache_write=1_000_000) == 5.0


def test_opus_is_the_only_claude_model():
    from projectmodel.ai.jobs import VOTE_POOL
    from projectmodel.ai.models import RETIRED
    assert [k for k, m in MODELS.items() if m.family == "claude"] == ["opus"]
    assert set(RETIRED) == {"fable", "sonnet", "haiku"}
    with pytest.raises(KeyError, match="retired"):
        get_model("sonnet")
    used = {m for j in JOBS.values() for m in (j.default, *j.contender, *j.escalate) if m} | set(VOTE_POOL)
    assert used <= set(MODELS)
    from projectmodel.api import agent as api_agent
    from projectmodel.app import agent_ui
    for picks, notes in ((api_agent.PICKS, api_agent.PICK_NOTE), (agent_ui.PICKS, agent_ui.PICK_NOTE)):
        assert set(picks) - {"auto"} <= set(MODELS) and set(notes) <= set(MODELS)  # the React app's and Streamlit's


def test_model_id_can_be_overridden(monkeypatch):
    monkeypatch.setenv("PM_MODEL_HYDROGEN", "gemini-4-hydrogen-001")
    assert MODELS["hydrogen"].id == "gemini-4-hydrogen-001"


def test_calls_off(monkeypatch):
    monkeypatch.setenv("PM_AI", "off")
    load_config.cache_clear()
    try:
        cfg = load_config()
        assert not cfg.ready and "PM_AI" in cfg.why_off
    finally:
        load_config.cache_clear()


def test_project_from_environment(monkeypatch):
    monkeypatch.delenv("PM_AI", raising=False)
    monkeypatch.setenv("PM_GCP_PROJECT", "my-proj")
    monkeypatch.setenv("PM_VERTEX_REGION", "us-east5")
    load_config.cache_clear()
    try:
        cfg = load_config()
        assert cfg.ready and cfg.project == "my-proj" and cfg.region_for("claude") == "us-east5"
    finally:
        load_config.cache_clear()


def test_service_account_from_the_app_secrets(monkeypatch):
    """Streamlit Cloud: no ADC, a key in the app's secrets gives the credentials and the project."""
    from google.oauth2 import service_account

    from projectmodel.ai import config
    seen = {}

    def fake_info(info, scopes):
        seen.update(info=info, scopes=scopes)
        return "CREDS"

    for var in ("PM_AI", "PM_GCP_PROJECT", "GOOGLE_CLOUD_PROJECT", "PM_VERTEX_REGION"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(config, "_secrets", lambda: {"service_account": {"type": "service_account",
                                                                         "project_id": "sa-proj"}})
    monkeypatch.setattr(service_account.Credentials, "from_service_account_info", staticmethod(fake_info))
    load_config.cache_clear()
    try:
        cfg = load_config()
        assert cfg.ready and cfg.project == "sa-proj" and cfg.credentials == "CREDS"
        assert seen["scopes"] == ["https://www.googleapis.com/auth/cloud-platform"]
        assert "CREDS" not in repr(cfg)
        client = SimpleNamespace()
        assert VertexGemini(cfg, client=client).client is client  # a given client is used as is
    finally:
        load_config.cache_clear()


def test_secrets_saved_while_running_reach_the_next_call(monkeypatch):
    """Streamlit Cloud: secrets pasted while the server runs must not need a restart."""
    from projectmodel.ai import calls, config
    for var in ("PM_AI", "PM_GCP_PROJECT", "GOOGLE_CLOUD_PROJECT"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(config, "_gcloud_project", lambda: None)
    monkeypatch.setattr(config, "_adc_project", lambda: None)
    monkeypatch.setattr(config, "_on_streamlit", lambda: True)
    monkeypatch.setattr(config, "_secret_sections", lambda: ["google_maps_api_key"])
    secrets = {}
    monkeypatch.setattr(config, "_secrets", lambda: dict(secrets))
    load_config.cache_clear()
    calls.set_default_router(None)
    try:
        before = calls.default_router()
        assert not before.ready and "[google_maps_api_key]" in before.why_not_ready()
        before.provider("gemini")  # a call while off creates NoModel: still not ready
        assert not before.ready
        secrets["project"] = "now-set"
        after = calls.default_router()
        assert after is not before and after.ready and after.config.project == "now-set"
        assert calls.default_router() is after  # same secrets: same router (it keeps what it learnt)
    finally:
        load_config.cache_clear()
        calls.set_default_router(None)


def test_a_broken_key_turns_calls_off_with_the_reason(monkeypatch):
    from projectmodel.ai import config
    monkeypatch.delenv("PM_AI", raising=False)
    monkeypatch.setattr(config, "_secrets", lambda: {"service_account": {"type": "service_account"}})
    load_config.cache_clear()
    try:
        cfg = load_config()
        assert not cfg.ready and "service account key" in cfg.why_off
    finally:
        load_config.cache_clear()


def test_every_prompt_loads_and_every_built_job_has_one():
    ids = {p.id for p in all_prompts()}
    assert {"point_class", "agent_chat"} <= ids
    for job in JOBS.values():
        assert job.default is None or job.default in MODELS
        assert all(m in MODELS for m in (*job.contender, *job.escalate))
        if job.status == "built":
            assert job.prompt in ids


def test_prompt_render_fills_placeholders_and_refuses_gaps():
    p = load_prompt("point_class")
    system, user = p.render(**point_values())
    assert "ZN-T" in user and "$" not in user and p.ref == "point_class@1"
    with pytest.raises(KeyError):
        p.render(name="x")


# router and logging ----------------------------------------------------------------------------------------------

def test_every_call_is_logged_with_job_prompt_tokens_and_cost():
    store = Store(":memory:")
    r = router("hello")
    resp = r.call("opus", ModelRequest("sys", [{"role": "user", "content": "hi"}]), job="agent_chat",
                  prompt="agent_chat@1", store=store, project="alpha/names_paths")
    assert resp.text == "hello" and resp.cost_usd > 0 and resp.call_id
    row = store.conn.execute("SELECT * FROM llm_calls").fetchone()
    assert row["job"] == "agent_chat" and row["prompt"] == "agent_chat@1" and row["ok"] == 1
    assert row["model"] == "claude-opus-5-5" and row["input_tokens"] == 100 and row["output_tokens"] == 20
    assert row["cost_usd"] == pytest.approx(resp.cost_usd)


def test_a_failed_call_is_logged_as_failed():
    store = Store(":memory:")
    with pytest.raises(ModelError):
        router(ModelError("HTTP 500")).call("opus", ModelRequest("s", [{"role": "user", "content": "x"}]),
                                            job="point_class", store=store)
    row = store.conn.execute("SELECT ok, error FROM llm_calls").fetchone()
    assert row["ok"] == 0 and "500" in row["error"]


def test_a_timed_out_call_is_logged_and_tried_once_more():
    from projectmodel.ai.providers import ModelTimeout

    store = Store(":memory:")
    req = ModelRequest("s", [{"role": "user", "content": "x"}])
    resp = router(ModelTimeout("stalled"), "ok").call("opus", req, job="point_class", store=store)
    assert resp.text == "ok"
    assert [r[0] for r in store.conn.execute("SELECT ok FROM llm_calls ORDER BY id")] == [0, 1]
    with pytest.raises(ModelTimeout):  # only once more
        router(ModelTimeout("a"), ModelTimeout("b"), "never").call("opus", req, job="point_class", store=store)


def test_a_stalled_gemini_stream_is_a_timeout_whatever_the_http_library():
    from projectmodel.ai.providers import ModelTimeout

    class ReadTimeout(Exception):  # requests' and httpx's names; neither needs to be installed
        pass

    class Models:
        def generate_content_stream(self, **_):
            raise ReadTimeout("read timed out after 90 s")

    p = VertexGemini(READY, client=SimpleNamespace(models=Models()))
    with pytest.raises(ModelTimeout, match="no answer in time"):
        p.complete(get_model("argon"), ModelRequest("s", [{"role": "user", "content": "x"}]))


def test_providers_have_a_request_timeout(monkeypatch):
    monkeypatch.setenv("PM_AI_TIMEOUT_S", "7")
    from projectmodel.ai.config import request_timeout_s

    assert request_timeout_s() == 7.0
    monkeypatch.setenv("PM_AI_TIMEOUT_S", "x")
    assert request_timeout_s() == 120.0


def test_the_eval_reuses_a_logged_answer_instead_of_paying_twice(monkeypatch, tmp_path):
    from projectmodel.scoring import eval as ev

    monkeypatch.setattr(ev, "ANSWERS", tmp_path / "answers.json")
    monkeypatch.setitem(ev._CACHE, "answers", {})
    store = Store(":memory:")
    q = {"key": "q1", "values": point_values()}
    first = ev.ask(q, "opus", router(answer("Zone_Air_Temperature_Sensor", 0.7)), store)
    assert first["class"] == "Zone_Air_Temperature_Sensor" and not first.get("cached")
    ev._CACHE["answers"] = {}  # the answers file is lost, as when a run is stopped before saving it
    again = ev.ask(q, "opus", router(), store)  # a provider with no answer left: any call would fail
    assert again["cached"] and again["class"] == "Zone_Air_Temperature_Sensor" and again["confidence"] == 0.7
    assert store.conn.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0] == 1
    assert ev.ask(q, "argon", router(answer("Zone_Air_Temperature_Sensor"), family="gemini"), store).get("cached") is None


def test_no_model_raises_unavailable_and_logs_nothing():
    store = Store(":memory:")
    r = Router(AIConfig(project=None, enabled=False, why_off="no GCP project"))
    with pytest.raises(ModelUnavailable, match="no GCP project"):
        r.call("opus", ModelRequest("s", [{"role": "user", "content": "x"}]), job="point_class", store=store)
    assert store.conn.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0] == 0


def test_images_are_logged_as_size_and_hash():
    store = Store(":memory:")
    img = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "A" * 5000}}
    router("ok").call("opus", ModelRequest("s", [{"role": "user", "content": [img]}]), job="snapshot_question",
                      store=store)
    logged = store.conn.execute("SELECT input FROM llm_calls").fetchone()[0]
    assert "A" * 100 not in logged and "5000 b64 chars" in logged


def test_old_llm_calls_table_gets_the_new_columns(tmp_path):
    db = tmp_path / "old.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE llm_calls (id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL, revision "
                "INTEGER NOT NULL, provider TEXT NOT NULL, model TEXT, input TEXT NOT NULL, output TEXT, cost_usd REAL "
                "NOT NULL DEFAULT 0, latency_s REAL NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT (datetime('now')))")
    con.execute("INSERT INTO llm_calls (project, revision, provider, input) VALUES ('p', 1, 'x', '{}')")
    con.commit()
    con.close()
    store = Store(db)
    cols = {r[1] for r in store.conn.execute("PRAGMA table_info(llm_calls)")}
    assert {"job", "prompt", "input_tokens", "ok", "error"} <= cols
    assert store.conn.execute("SELECT ok FROM llm_calls").fetchone()[0] == 1


# jobs ------------------------------------------------------------------------------------------------------------

def test_job_returns_typed_json_from_the_default_model():
    store = Store(":memory:")
    res = run_job("point_class", point_values(), router=router(answer("Zone_Air_Temperature_Sensor"), family="gemini"),
                  store=store)
    assert res.output["class"] == "Zone_Air_Temperature_Sensor" and res.model == "argon" and not res.escalated
    assert store.conn.execute("SELECT prompt FROM llm_calls").fetchone()[0] == "point_class@1"


def test_an_answer_outside_the_candidates_escalates():
    store = Store(":memory:")
    r = Router(READY, providers={"gemini": Scripted([answer("Made_Up_Class")]),
                                 "claude": Scripted([answer("Zone_Air_Temperature_Sensor")])})
    res = run_job("point_class", point_values(), router=r, store=store)
    assert [a["model"] for a in res.attempts] == ["argon", "opus"] and res.escalated
    assert "not one of the candidates" in res.attempts[0]["problem"]
    assert res.output["class"] == "Zone_Air_Temperature_Sensor"
    assert store.conn.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0] == 2


def test_invalid_json_escalates_then_fails_when_every_model_fails():
    store = Store(":memory:")
    with pytest.raises(ModelError, match="every model failed"):
        run_job("point_class", point_values(), store=store, router=Router(READY, providers={
            "gemini": Scripted(["not json"]), "claude": Scripted(['{"class": 3}'])}))
    rows = store.conn.execute("SELECT ok FROM llm_calls").fetchall()
    assert [r[0] for r in rows] == [0, 1]  # the first call's output was not JSON; the second failed the schema


def test_planned_jobs_fail_clearly(monkeypatch):
    # every job of jobs.py is built since Q1 (each has a bake-off): a planned one still fails clearly
    from dataclasses import replace
    monkeypatch.setitem(JOBS, "schedule_layout", replace(JOBS["schedule_layout"], status="planned", prompt=None))
    with pytest.raises(ModelError, match="planned"):
        run_job("schedule_layout", {}, router=router())


def test_every_job_is_built():
    assert [j.id for j in JOBS.values() if j.status != "built" or not j.prompt] == []


# mapper ----------------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


def test_candidate_definitions_come_from_brick(km):
    assert "temperature" in class_definition(km, "Zone_Air_Temperature_Sensor").lower()


def test_mapper_uses_the_point_class_job_for_leftovers_only(km):
    store = Store(":memory:")
    recs = [RawRecord("p1", "test", "t.csv", 1, "MAT", path="AHU-1"),
            RawRecord("p2", "test", "t.csv", 2, "Sply Tmp Alt", path="AHU-1")]
    clf = JobClassifier(km, router=Router(READY, providers={"gemini": _PickFirst()}))
    summary = Mapper(km, llm=clf, llm_below=0.99).run(recs, store, "t")
    rows = store.conn.execute("SELECT job, project, revision FROM llm_calls").fetchall()
    assert summary["llm_calls"] == len(rows) >= 1
    assert all(r["job"] == "point_class" and r["project"] == "t" and r["revision"] == 1 for r in rows)
    assert any(n["method"] == "llm" for n in store.nodes("t", "point"))


def test_a_sure_model_still_goes_to_review(km):
    from projectmodel.mapper.pipeline import LLM_CAP
    from projectmodel.scoring.score import DEFAULT_ACCEPT
    store = Store(":memory:")
    recs = [RawRecord("p1", "test", "t.csv", 1, "Sply Tmp Alt", path="AHU-1")]
    clf = JobClassifier(km, router=Router(READY, providers={"gemini": _PickFirst(0.99)}))
    Mapper(km, llm=clf, llm_below=0.99).run(recs, store, "t")
    (n,) = [n for n in store.nodes("t", "point") if n["method"] == "llm"]
    assert n["confidence"] == LLM_CAP < DEFAULT_ACCEPT
    logged = json.loads(store.conn.execute("SELECT output FROM llm_calls").fetchone()[0])[0]["text"]
    assert json.loads(logged)["confidence"] == 0.99  # the model's own number is kept in the log


def test_mapper_without_credentials_keeps_the_rules_answer(km):
    store = Store(":memory:")
    clf = JobClassifier(km, router=Router(AIConfig(project=None, enabled=False, why_off="off")))
    recs = [RawRecord("p1", "test", "t.csv", 1, "Sply Tmp Alt", path="AHU-1")]
    Mapper(km, llm=clf, llm_below=0.99).run(recs, store, "t")
    assert clf.unavailable and store.conn.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0] == 0


def test_provider_names():
    assert get_provider("none").name == "none"
    assert get_provider("vertex").name.startswith("vertex") and get_provider("opus").name.startswith("vertex")
    for name in ("gpt", "haiku", "sonnet"):
        with pytest.raises(ValueError):
            get_provider(name)


class _PickFirst:
    """Answers point_class with the first candidate, like a cautious model."""
    name = "pick-first"

    def __init__(self, confidence=0.7):
        self.confidence = confidence

    def complete(self, model, req, on_text=None):
        user = req.messages[0]["content"]
        first = next(line[2:].split(":")[0] for line in user.splitlines() if line.startswith("- "))
        text = answer(first, self.confidence)
        return ModelResponse(text, [{"type": "text", "text": text}], [], "end_turn", 50, 10, model=model.key)


# provider adapters against fake SDK clients ----------------------------------------------------------------------

class _Block(SimpleNamespace):
    def to_dict(self):
        return dict(self.__dict__)


class _FakeStream:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    @property
    def text_stream(self):
        return iter(["Hel", "lo"])

    def get_final_message(self):
        return self.msg


class _FakeAnthropic:
    def __init__(self):
        self.kwargs = None
        self.messages = self

    def stream(self, **kwargs):
        self.kwargs = kwargs
        usage = SimpleNamespace(input_tokens=10, output_tokens=5, cache_read_input_tokens=1000,
                                cache_creation_input_tokens=0)
        msg = SimpleNamespace(content=[_Block(type="text", text="Hello"),
                                       _Block(type="tool_use", id="tu1", name="describe", input={"node_id": "eq:x"})],
                              stop_reason="tool_use", usage=usage)
        return _FakeStream(msg)


def test_vertex_claude_request_shape_and_response():
    fake = _FakeAnthropic()
    seen = []
    tools = [{"name": "describe", "description": "d", "input_schema": {"type": "object"}, "runs": "server"}]
    resp = VertexClaude(READY, client=fake).complete(
        get_model("opus"), ModelRequest("sys", [{"role": "user", "content": "hi"}], tools=tools,
                                          json_schema={"type": "object"}, effort="low"), seen.append)
    k = fake.kwargs
    assert k["model"] == "claude-opus-5-5" and k["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert k["tools"] == [{"name": "describe", "description": "d", "input_schema": {"type": "object"}}]
    assert k["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": {"type": "object"}}}
    assert "thinking" not in k and "temperature" not in k
    assert seen == ["Hel", "lo"] and resp.text == "Hello" and resp.cache_read == 1000
    assert resp.tool_calls[0].name == "describe" and resp.tool_calls[0].input == {"node_id": "eq:x"}


class _FakeGenai:
    """generate_content_stream answering with scripted chunks: each a list of google.genai Parts, the last one with
    the finish reason and usage."""

    def __init__(self, *turns, finish="STOP"):
        from google.genai import types
        self.models = self
        self.call = None
        self.calls = []
        self.turns = list(turns) or [[[types.Part(text='{"a"')], [types.Part(text=": 1}")]]]
        self.finish = finish

    def generate_content_stream(self, model, contents, config):
        from google.genai import types
        self.call = (model, contents, config)
        self.calls.append(self.call)
        chunks = self.turns.pop(0)
        usage = SimpleNamespace(prompt_token_count=200, cached_content_token_count=50, candidates_token_count=30,
                                thoughts_token_count=10)
        for i, parts in enumerate(chunks):
            last = i == len(chunks) - 1
            cand = SimpleNamespace(content=types.Content(role="model", parts=parts),
                                   finish_reason=SimpleNamespace(value=self.finish) if last else None)
            yield SimpleNamespace(usage_metadata=usage if last else None, candidates=[cand])


def test_vertex_gemini_tool_round_trip_keeps_signatures():
    from google.genai import types
    sig = b"\x01sig"
    fake = _FakeGenai(
        [[types.Part(text="thinking", thought=True), types.Part(text="Let me look. ")],
         [types.Part(function_call=types.FunctionCall(name="describe", args={"node_id": "eq:x"}),
                     thought_signature=sig)]],
        [[types.Part(text="It is a VAV [[eq:x]] *likely*.")]])
    g = VertexGemini(READY, client=fake)
    tools = [{"name": "describe", "description": "d", "input_schema": {"type": "object", "properties": {}}}]
    msgs = [{"role": "user", "content": "what is eq:x?"}]
    seen = []
    r1 = g.complete(get_model("argon"), ModelRequest("sys", msgs, tools=tools, effort="medium"), seen.append)
    assert seen == ["Let me look. "] and r1.stop_reason == "tool_use"
    (tc,) = r1.tool_calls
    assert tc.name == "describe" and tc.input == {"node_id": "eq:x"}
    assert r1.content[1]["_gemini_sig"] and r1.content[1]["_gemini_id"] is None
    _, _, config = fake.call
    assert config.tools[0].function_declarations[0].name == "describe"
    assert config.thinking_config.thinking_level.value == "MEDIUM"
    msgs += [{"role": "assistant", "content": r1.content},
             {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tc.id, "content": '{"class": "VAV"}'}]}]
    r2 = g.complete(get_model("argon"), ModelRequest("sys", msgs, tools=tools))
    assert r2.stop_reason == "end_turn" and r2.text.startswith("It is a VAV")
    _, contents, _ = fake.call
    call_part = contents[1].parts[1]
    assert call_part.function_call.name == "describe" and call_part.thought_signature == sig
    assert call_part.function_call.id is None
    resp_part = contents[2].parts[0].function_response
    assert resp_part.name == "describe" and resp_part.response == {"output": {"class": "VAV"}} and resp_part.id is None


def test_claude_gets_clean_messages_after_gemini_turns():
    from projectmodel.ai.providers import _clean
    msgs = [{"role": "assistant", "content": [{"type": "text", "text": ""},
                                              {"type": "tool_use", "id": "gm_0_describe", "name": "describe",
                                               "input": {}, "_gemini_sig": "AQ==", "_gemini_id": None}]}]
    assert _clean(msgs)[0]["content"] == [{"type": "tool_use", "id": "gm_0_describe", "name": "describe", "input": {}}]
    assert msgs[0]["content"][1]["_gemini_sig"] == "AQ=="  # the conversation itself keeps them


def test_claude_drops_thinking_of_answered_turns_only():
    """A signed thinking block is bound to the system prompt and tools it came with; ours change between turns, so
    the thinking of answered turns is left out (Vertex 400 'Invalid signature in thinking block'), the current
    turn's kept for its tool calls."""
    from projectmodel.ai.providers import _clean
    think = lambda s: {"type": "thinking", "thinking": "...", "signature": s}  # noqa: E731
    msgs = [
        {"role": "user", "content": "What feeds VAV 1-2-14?"},
        {"role": "assistant", "content": [think("old"), {"type": "tool_use", "id": "t1", "name": "upstream",
                                                          "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "{}"}]},
        {"role": "assistant", "content": [think("old2"), {"type": "text", "text": "AHU-2."}]},
        {"role": "user", "content": "And its sequence?"},
        {"role": "assistant", "content": [think("new"), {"type": "tool_use", "id": "t2", "name": "read_sequence",
                                                          "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t2", "content": "{}"}]},
    ]
    out = _clean(msgs)
    sigs = [b.get("signature") for m in out if isinstance(m["content"], list) for b in m["content"]
            if b.get("type") == "thinking"]
    assert sigs == ["new"]
    assert out[1]["content"] == [{"type": "tool_use", "id": "t1", "name": "upstream", "input": {}}]
    assert out[3]["content"] == [{"type": "text", "text": "AHU-2."}]


@pytest.fixture
def opus_first(monkeypatch):
    """point_class as a job whose default is Opus and whose contender is Argon (sequence_read's shape)."""
    from dataclasses import replace
    monkeypatch.setitem(JOBS, "point_class", replace(JOBS["point_class"], default="opus", contender=("argon",),
                                                     escalate=()))


def test_not_enabled_models_fall_back_to_the_contender(tmp_path, opus_first):
    from projectmodel.ai import ModelNotEnabled
    store = Store(tmp_path / "kg.sqlite")
    answer_ = '{"class": "Zone_Air_Temperature_Sensor", "confidence": 0.9, "why": "ZN-T"}'
    claude, gemini = Scripted([ModelNotEnabled("Claude Opus 5.5: HTTP 404: not found")]), Scripted([answer_, answer_])
    r = Router(READY, providers={"claude": claude, "gemini": gemini})
    assert run_job("point_class", point_values(), router=r, store=store).model == "argon"
    assert set(r.not_enabled) == {"opus"}
    assert run_job("point_class", point_values(), router=r, store=store).model == "argon"
    assert [m for m, _ in claude.requests] == ["opus"]  # learnt once: the second run goes straight to argon
    oks = sqlite3.connect(tmp_path / "kg.sqlite").execute("SELECT model, ok FROM llm_calls ORDER BY id").fetchall()
    assert oks == [("claude-opus-5-5", 0), ("gemini-4-argon", 1), ("gemini-4-argon", 1)]


def test_a_job_that_fails_its_checks_does_not_fall_to_the_contender(opus_first):
    gemini = Scripted([])
    r = Router(READY, providers={"claude": Scripted(['{"class": "Made_Up", "confidence": 0.9, "why": "x"}']),
                                 "gemini": gemini})
    with pytest.raises(ModelError, match="every model failed"):
        run_job("point_class", point_values(), router=r)
    assert gemini.requests == []


def test_status_errors_name_models_that_are_not_enabled():
    from projectmodel.ai import ModelNotEnabled
    from projectmodel.ai.providers import _status_error
    m = get_model("opus")
    assert isinstance(_status_error(m, 403, "requires data sharing to be enabled"), ModelNotEnabled)
    assert isinstance(_status_error(m, 404, "Publisher model ... was not found"), ModelNotEnabled)
    e = _status_error(m, 429, "quota")
    assert isinstance(e, ModelError) and not isinstance(e, ModelNotEnabled)



def test_vertex_gemini_request_shape_and_response():
    fake = _FakeGenai()
    pdf = {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": "JVBERg=="}}
    resp = VertexGemini(READY, client=fake).complete(
        get_model("hydrogen"), ModelRequest("sys", [{"role": "user", "content": [pdf, {"type": "text", "text": "q"}]}],
                                            json_schema={"type": "object"}))
    model, contents, config = fake.call
    assert model == "gemini-4-hydrogen" and contents[0].role == "user" and len(contents[0].parts) == 2
    assert config.system_instruction == "sys" and config.response_mime_type == "application/json"
    assert resp.text == '{"a": 1}' and resp.input_tokens == 150 and resp.cache_read == 50 and resp.output_tokens == 40


class _FakeResponse:
    def __init__(self, status, data=None, text=""):
        self.status_code, self._data, self.text = status, data, text

    def json(self):
        return self._data


class _FakeSession:
    def __init__(self, response):
        self.response, self.calls = response, []

    def post(self, url, json=None, timeout=None):
        self.calls.append((url, json))
        return self.response


def test_vertex_openai_request_shape_and_response():
    from projectmodel.ai.providers import VertexOpenAI
    img = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw=="}}
    fake = _FakeSession(_FakeResponse(200, {
        "choices": [{"message": {"content": '{"a": 1}'}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 200, "completion_tokens": 40, "prompt_tokens_details": {"cached_tokens": 50}}}))
    resp = VertexOpenAI(READY, session=fake).complete(
        get_model("astra"), ModelRequest("sys", [{"role": "user", "content": [img, {"type": "text", "text": "q"}]}],
                                         json_schema={"type": "object"}))
    url, body = fake.calls[0]
    assert url.endswith("/endpoints/openapi/chat/completions") and f"/projects/{READY.project}/" in url
    assert body["model"] == "openai/gpt-6-astra" and body["messages"][0] == {"role": "system", "content": "sys"}
    assert body["messages"][1]["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert body["response_format"]["json_schema"]["schema"] == {"type": "object"}
    assert resp.text == '{"a": 1}' and resp.input_tokens == 150 and resp.cache_read == 50 and resp.output_tokens == 40
    assert resp.stop_reason == "end_turn" and get_model("astra").family == "openai"


def test_vertex_openai_without_access_is_not_enabled():
    from projectmodel.ai import ModelNotEnabled
    from projectmodel.ai.providers import VertexOpenAI
    fake = _FakeSession(_FakeResponse(404, text="Publisher model openai/gpt-6-astra was not found"))
    with pytest.raises(ModelNotEnabled):
        VertexOpenAI(READY, session=fake).complete(get_model("astra"), ModelRequest("s", [{"role": "user", "content": "q"}]))


def test_vertex_openai_tool_round_trip():
    from projectmodel.ai.providers import VertexOpenAI, _openai_messages
    fake = _FakeSession(_FakeResponse(200, {"choices": [{"message": {"content": None, "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "find", "arguments": '{"q": "AHU-1"}'}}]},
        "finish_reason": "tool_calls"}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}))
    resp = VertexOpenAI(READY, session=fake).complete(
        get_model("astra"), ModelRequest("s", [{"role": "user", "content": "q"}],
                                         tools=[{"name": "find", "description": "d", "input_schema": {"type": "object"}}]))
    assert resp.stop_reason == "tool_use" and resp.tool_calls[0].input == {"q": "AHU-1"}
    back = _openai_messages("", [{"role": "assistant", "content": resp.content},
                                 {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1",
                                                               "content": "found"}]}])
    assert back[0]["tool_calls"][0]["id"] == "c1" and back[1] == {"role": "tool", "tool_call_id": "c1", "content": "found"}
