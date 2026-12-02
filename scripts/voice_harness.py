"""Voice harness for D4: speak the done-when commands to the real Gemini Live API through the real dock, and measure
how long the screen takes to change after the end of speech.

    .venv/bin/python scripts/voice_harness.py                  spoken (synthesized speech) and typed, once each
    .venv/bin/python scripts/voice_harness.py --repeat 3       three passes of each, for p50 / p95
    .venv/bin/python scripts/voice_harness.py --mode audio     spoken only (or --mode text)
    .venv/bin/python scripts/voice_harness.py --suite parity   voice parity: 38 utterances across every page, with
                                                               questions back ("which AHU?") and writes held for a yes

How it works: it starts the API in this process on a copy of data/kg.sqlite and of library/ (a confirmed proposal
never touches the real ones), opens the React app in headless Chrome, and starts a call through window.pmVoice, the
same LiveSession the Phone button starts, with no microphone. Spoken mode makes each command with macOS `say`
(16-bit PCM at 16 kHz) and feeds it in real time, then silence, so Live's own voice activity detection hears the end.
Typed mode sends the words with the Live API's text input. The browser talks to Vertex AI directly with the token
the server mints, as in the app.

Latency is the dock's own number: from the end of speech (the last loud audio chunk sent, or when the words were
typed) to the moment the screen action finished. Edits are checked in the API: the proposal must wait (status
proposed) until the spoken "yes", then be confirmed with via=voice.

Writes reports/voice/voice_harness.json and voice_harness.md. Every Live session is logged in llm_calls of the copy
(job agent_voice_live), with its cost.
"""
from __future__ import annotations

import argparse
import base64
import json
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel import proposals as pr  # noqa: E402
from projectmodel.headless import Browser, PageError  # noqa: E402

PROJECT = ("alpha", "names_paths")
SCREEN = {"navigate", "show_floor", "select", "highlight", "focus", "set_view", "simulate", "fill_form", "open_document",
          "open_source", "press", "grid", "scroll", "review", "set_class", "export_output", "example_project",
          "setup_step", "use_document"}
OUT = ROOT / "reports/voice"

# (words, what must happen). "screen": a screen tool that must succeed (and the path to end on); "propose": the
# proposal kind that must be waiting; "confirm": the last proposal must be confirmed by voice.
SCRIPT = [
    ("show me the 3D digital twin", {"screen": "navigate", "path": "/twin"}),
    ("go to floor 2", {"screen": "show_floor"}),
    ("explode the AHU", {"screen": "set_view", "target": True}),
    ("X-ray", {"screen": "set_view"}),
    ("add a heat exchanger on the chilled water loop", {"propose": "add"}),
    ("yes", {"confirm": True}),
    ("swap the chillers for Carrier 30XV", {"propose": "swap_model"}),
    ("yes", {"confirm": True}),
]
# more screen commands, for the latency spread (no edits: they would pile up proposals)
EXTRA = [
    ("open the tree", {"screen": "navigate", "path": "/tree"}),
    ("show me the 3D digital twin", {"screen": "navigate", "path": "/twin"}),
    ("top view", {"screen": "set_view"}),
    ("explode the AHU", {"screen": "set_view", "target": True}),
    ("turn off X-ray", {"screen": "set_view"}),
]


# Voice parity (voice-and-actions.md): anything a click does, by voice, across the pages. Spoken in this order: each
# step starts where the one before left the screen. "screen": a tool that must succeed (any of several, "|"), "path":
# where it must end; "ask": the agent must ask which one (a tool answered `ask`, or a question back) and change
# nothing; "waits": a write held for a yes (a tool answered `needs_confirm`, and the dock shows it waiting);
# "decided": the held write was confirmed (yes) or dropped (no); "answer": words only.
PARITY = [
    ("open the review page", {"screen": "navigate", "path": "/review"}),
    ("filter the table on VAV", {"screen": "grid|review"}),
    ("sort it by confidence", {"screen": "grid"}),
    ("select the first three rows", {"screen": "grid|review"}),
    ("accept them", {"screen": "review|press", "waits": True}),
    ("yes, go ahead", {"decided": "yes"}),
    ("open the point schedule", {"screen": "navigate", "path": "/points"}),
    ("filter on discharge air temperature", {"screen": "grid"}),
    ("go to the documents page", {"screen": "navigate", "path": "/documents"}),
    ("show me the equipment schedules document", {"screen": "open_document|use_document"}),
    ("go to the deliverables", {"screen": "navigate", "path": "/outputs"}),
    ("download the point list", {"screen": "export_output|press"}),
    ("open the digital twin", {"screen": "navigate", "path": "/twin"}),
    ("go to floor 2", {"screen": "show_floor"}),
    ("explode the AHU", {"ask": True}),
    ("AHU 2", {"screen": "set_view|focus|select"}),
    ("X-ray", {"screen": "set_view"}),
    ("top view", {"screen": "set_view"}),
    ("show me the exhaust fan", {"ask": True}),
    ("EF 3", {"screen": "select|focus|highlight|navigate"}),
    ("open the tree", {"screen": "navigate", "path": "/tree"}),
    ("open VAV 1-2-14", {"screen": "navigate|select|focus|press"}),
    ("go to sequences", {"screen": "navigate", "path": "/sequences"}),
    ("run a simulation of AHU 2", {"screen": "simulate"}),
    ("pause it", {"screen": "simulate|press"}),
    ("switch to the light theme", {"screen": "set_view|press"}),
    ("back to dark", {"screen": "set_view|press"}),
    ("make the agent panel wider", {"screen": "set_view"}),
    ("open the notes page", {"screen": "navigate", "path": "/notes"}),
    ("add a note: check the damper actuator on AHU 2", {"screen": "fill_form|press", "waits": True}),
    ("no, cancel that", {"decided": "no"}),
    ("go to add a building", {"screen": "navigate", "path": "/setup"}),
    ("start the Troop D example", {"screen": "example_project|press", "waits": True}),
    ("yes", {"decided": "yes"}),
    ("go to the floor plans step", {"screen": "setup_step|press"}),
    ("use the example's floor plans", {"screen": "use_document|press", "waits": True}),
    ("yes please", {"decided": "yes"}),
    ("what can I do on this page?", {"answer": True}),
]


def intake_defaults(root: Path) -> list[tuple[object, tuple]]:
    """Point the guided setup's buildings at `root` (a building the run starts never lands in data/intake): the
    defaults of Intake() and Intake.create(). Returns what to put back: [(function, old defaults)]."""
    from projectmodel.intake import state
    old = []
    for f in (state.Intake.__init__, state.Intake.create.__func__):
        old.append((f, f.__defaults__))
        f.__defaults__ = tuple(root if d == state.INTAKE_DIR else d for d in f.__defaults__)
    state.INTAKE_DIR = root
    return old


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_api(db: Path, port: int):
    import uvicorn
    from projectmodel.api.main import create_app
    server = uvicorn.Server(uvicorn.Config(create_app(db), host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(200):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1)
            return server
        except Exception:  # noqa: BLE001
            time.sleep(0.1)
    raise RuntimeError("the API did not start")


def api(port: int, path: str) -> dict:
    return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=20).read())


def speech(words: str, cache: Path, voice: str = "Samantha") -> str:
    """Base64 PCM16 at 16 kHz of `words` spoken by macOS `say`."""
    f = cache / (words.replace(" ", "_") + ".wav")
    if not f.exists():
        subprocess.run(["say", "-v", voice, "-o", str(f), "--data-format=LEI16@16000", words], check=True)
    with wave.open(str(f)) as w:
        assert w.getframerate() == 16000 and w.getsampwidth() == 2 and w.getnchannels() == 1, f
        return base64.b64encode(w.readframes(w.getnframes())).decode()


def turns(page) -> list[dict]:
    return page.eval("JSON.parse(JSON.stringify(window.pmVoice.turns()))") or []


def wait_turn(page, before: int, timeout: float = 30) -> dict | None:
    """What the call did after `before`, once it has answered and gone quiet, as a person would wait before speaking
    again: a finished turn that did or said something, then the spoken answer (or 6 s more), then 2 s of listening
    with no new turn. Turns after `before` are merged (the answer can come in a later turn than the tool call)."""
    end = time.time() + timeout
    first = None
    count, still = -1, time.time()
    while time.time() < end:
        ts = turns(page)[before:]
        if len(ts) != count:
            count, still = len(ts), time.time()
        if first is None and any(t.get("said") or t.get("tools") for t in ts):
            first = time.time()
        if first is not None:
            said = any(t.get("said") for t in ts)
            quiet = page.eval("window.pmVoice.state()") == "listening" and time.time() - still > 2
            if quiet and (said or time.time() - first > 6):
                break
        time.sleep(0.25)
    if first is None:
        return None
    return {"heard": " ".join(t.get("heard", "") for t in ts).strip(),
            "said": " ".join(t.get("said", "") for t in ts).strip(),
            "tools": [x for t in ts for x in t.get("tools", [])],
            "latency_ms": next((t["latency_ms"] for t in ts if t.get("latency_ms") is not None), None)}


def run_pass(page, port: int, mode: str, script, cache: Path, log: list[dict]) -> None:
    site, inp = PROJECT
    for words, want in script:
        dropped = ""
        if page.eval("window.pmVoice.state()") == "closed":  # the call dropped: say why, open a new one
            dropped = page.eval("window.pmVoice.why()") or "closed"
            print(f"  call dropped ({dropped}); starting a new one", flush=True)
            page.eval("window.pmVoice.start('call')", timeout=40)
        before = len(turns(page))
        t0 = time.time()
        try:
            if mode == "audio":
                page.eval(f"window.pmVoice.feed({json.dumps(speech(words, cache))}, 1200)", timeout=60)
            else:
                page.eval(f"window.pmVoice.text({json.dumps(words)})")
        except PageError as e:
            log.append({"mode": mode, "words": words, "want": want, "ok": False, "why": f"call dropped: {e}",
                        "heard": "", "said": "", "tools": [], "latency_ms": None})
            print(f"  BAD [{mode}] {words!r:52} call dropped: {page.eval('window.pmVoice.why()')}", flush=True)
            continue
        t = wait_turn(page, before)
        time.sleep(0.4)  # let the dock publish what is on screen
        path = page.eval("location.pathname + location.search")
        row = {"mode": mode, "words": words, "want": want, "path": path, "wall_s": round(time.time() - t0, 2),
               "dropped_before": dropped,
               **(t or {"heard": "", "said": "", "tools": [], "latency_ms": None})}
        ok, why = True, []
        tools = row["tools"]
        pending = page.eval("window.pmVoice.pending && window.pmVoice.pending()")
        row["pending"] = pending
        if want.get("ask"):
            asked = any(x.get("ask") for x in tools) or "?" in row["said"]
            changed = [x["name"] for x in tools if x["ok"] and not x.get("ask") and x["name"] != "read_screen"
                       and x["name"] in SCREEN]
            ok = asked and not changed
            if not asked:
                why.append("did not ask which one")
            if changed:
                why.append(f"changed the screen anyway ({', '.join(changed)})")
        if want.get("waits"):
            if not (any(x.get("waits") for x in tools) and pending):
                ok, _ = False, why.append("no write waiting for a yes")
        if want.get("decided"):
            yes = want["decided"] == "yes"
            conf = [x for x in tools if x["name"] == "confirm_action"]
            ok = not pending and (not yes or any(x["ok"] for x in conf))
            if pending:
                why.append(f"still waiting: {pending}")
            elif yes and not any(x["ok"] for x in conf):
                why.append("no confirm_action")
        if want.get("answer"):
            ok = bool(row["said"])
            if not ok:
                why.append("said nothing")
        if "screen" in want:
            names = want["screen"].split("|")
            hit = [x for x in tools if x["name"] in names]
            ok = ok and bool(hit) and any(x["ok"] for x in hit)
            if not hit:
                why.append(f"no {want['screen']} call")
            elif not any(x["ok"] for x in hit):
                why.append("the call failed")
            if want.get("target") and not any(x["args"].get("target") for x in hit):
                ok, _ = False, why.append("no unit named (the whole view changed instead)")
            if want.get("path") and not path.split("?")[0].endswith(want["path"]):
                ok, _ = False, why.append(f"ended on {path}")
            if row["latency_ms"] is None:
                why.append("no latency measured")
        if "propose" in want:
            ps = api(port, f"/api/projects/{site}/{inp}/proposals?status=proposed")["proposals"]
            mine = [p for p in ps if p["kind"] == want["propose"]]
            ok = bool(mine)
            row["proposal"] = mine[-1] if mine else None
            if not mine:
                why.append(f"no {want['propose']} proposal waiting in Review")
        if want.get("confirm"):
            last = next((r.get("proposal") for r in reversed(log) if r.get("proposal")), None)
            ps = api(port, f"/api/projects/{site}/{inp}/proposals?status=all")["proposals"]
            now = next((p for p in ps if last and p["id"] == last["id"]), None)
            ok = bool(now and now["status"] == "confirmed" and now["decided_via"] == "voice")
            row["decided"] = now and {k: now[k] for k in ("id", "status", "decided_via", "heard")}
            if not ok:
                why.append(f"proposal {last and last['id']} is {now and now['status']}")
        if t is None:
            ok, why = False, [f"no answer in 30 s (call {page.eval('window.pmVoice.state()')}: "
                              f"{page.eval('window.pmVoice.why()')})"]
        row.update(ok=ok, why="; ".join(why))
        log.append(row)
        lat = f"{row['latency_ms']} ms" if row["latency_ms"] is not None else "-"
        print(f"  {'ok ' if ok else 'BAD'} [{mode}] {words!r:52} {lat:>8}  "
              f"{', '.join(x['name'] for x in tools) or '-'}  “{row['said'][:70]}”  {row['why']}"
              f"{'  [' + next((x['error'] for x in tools if x.get('error')), '')[:120] + ']' if any(x.get('error') for x in tools) else ''}",
              flush=True)
        time.sleep(1.0)


def pct(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--mode", choices=["both", "audio", "text"], default="both")
    ap.add_argument("--repeat", type=int, default=1, help="passes of the extra screen commands, for p50/p95")
    ap.add_argument("--db", type=Path, default=ROOT / "data/kg.sqlite")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--suite", choices=["d4", "parity"], default="d4",
                    help="d4: the original done-when commands; parity: every page, questions back, held writes")
    a = ap.parse_args()

    work = Path(tempfile.mkdtemp(prefix="pm-voice-"))
    db = work / "kg.sqlite"
    shutil.copy(a.db, db)
    shutil.copytree(ROOT / "library", work / "library")
    pr.LIBRARY_ROOT = work / "library"  # a confirmed swap files its library entry here, not in the repo
    intake_defaults(work / "intake")  # a building the guided setup starts goes in the copy too
    cache = work / "speech"
    cache.mkdir()
    port = free_port()
    server = start_api(db, port)
    print(f"API on {port}, database copy {db}")

    modes = ["audio", "text"] if a.mode == "both" else [a.mode]
    log: list[dict] = []
    sessions = []
    with Browser(gpu=True, headless=not a.headed) as b:
        page = b.open(f"http://127.0.0.1:{port}/p/{PROJECT[0]}/{PROJECT[1]}/tree")
        for _ in range(100):
            try:
                if page.eval("!!window.pmVoice"):
                    break
            except PageError:
                pass
            time.sleep(0.2)
        for mode in modes:
            page.eval(f"location.href = '/p/{PROJECT[0]}/{PROJECT[1]}/tree'")
            time.sleep(2.5)
            info = page.eval("window.pmVoice.start('call')", timeout=40)
            sessions.append({"mode": mode, **(info or {})})
            print(f"{mode}: call open on {info}")
            if a.suite == "parity":
                for _ in range(a.repeat):
                    run_pass(page, port, mode, PARITY, cache, log)
                    page.eval(f"window.pmVoice.act('navigate', {{page: 'tree'}})")
                    time.sleep(1.5)
            else:
                run_pass(page, port, mode, SCRIPT, cache, log)
                for _ in range(a.repeat):
                    run_pass(page, port, mode, EXTRA, cache, log)
            sessions[-1]["notes"] = page.eval("window.pmVoice.notes && window.pmVoice.notes()")
            page.eval("window.pmVoice.stop()")
            time.sleep(1.5)
        errors = [c["text"] for c in page.console if c["level"] in ("error", "exception")]
    server.should_exit = True

    screen = [r for r in log if "screen" in r["want"] and r["latency_ms"] is not None]
    by_mode = {m: [r["latency_ms"] for r in screen if r["mode"] == m] for m in modes}
    allx = [r["latency_ms"] for r in screen]
    for r in screen:  # the screen part: running the action (a page or a cold 3D viewer loading); the rest is the model
        r["screen_ms"] = sum(x["ms"] for x in r["tools"] if x["name"] == r["want"]["screen"])
        r["model_ms"] = max(r["latency_ms"] - r["screen_ms"], 0)
    model_x = [r["model_ms"] for r in screen]
    warm = [r["latency_ms"] for r in screen if r["screen_ms"] < 1000]

    def stats(xs: list) -> dict:
        return {"n": len(xs), "p50": pct(xs, .5), "p95": pct(xs, .95), "under_2s": sum(v <= 2000 for v in xs)}
    import sqlite3
    with sqlite3.connect(db) as c:
        calls = c.execute("SELECT COUNT(*), COALESCE(SUM(cost_usd),0) FROM llm_calls WHERE job='agent_voice_live'"
                          ).fetchone()
    summary = {
        "when": time.strftime("%Y-%m-%d %H:%M"), "project": "/".join(PROJECT), "sessions": sessions,
        "commands": len(log), "ok": sum(r["ok"] for r in log),
        "suite": a.suite, "pass_rate": round(sum(r["ok"] for r in log) / max(1, len(log)), 3),
        "asked_when_unclear": [r["ok"] for r in log if r["want"].get("ask")],
        "held_for_a_yes": [r["ok"] for r in log if r["want"].get("waits")],
        "screen_notes": [s.get("notes") for s in sessions],
        "done_when": {w: all(r["ok"] for r in log if r["words"] == w) for w, _ in (SCRIPT if a.suite == "d4" else PARITY)
                      if not w.startswith(("yes", "no"))},
        "spoken_yes_confirms": all(r["ok"] for r in log if r["words"] == "yes"),
        "latency_ms": {"all": stats(allx), **{m: stats(x) for m, x in by_mode.items()},
                       "screen_already_loaded": stats(warm), "model_part": stats(model_x)},
        "live_sessions_logged": calls[0], "live_cost_usd": round(calls[1], 4),
        "console_errors": errors[:10],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    name = "voice_harness" if a.suite == "d4" else "voice_parity"
    (OUT / f"{name}.json").write_text(json.dumps({"summary": summary, "runs": log}, indent=1, default=str))
    lines = [f"# Voice harness · {summary['when']}", "",
             f"Suite {a.suite}. {summary['ok']} of {summary['commands']} commands did what they should "
             f"({summary['pass_rate']:.0%}), against the real Gemini Live "
             f"API ({', '.join(str(s.get('model')) + ' in ' + str(s.get('region')) for s in sessions)}).", "",
             "Latency, end of speech to screen change (ms):", "",
             "| | n | p50 | p95 | within 2 s |", "|---|---|---|---|---|"]
    for k, v in summary["latency_ms"].items():
        lines.append(f"| {k} | {v['n']} | {v['p50']} | {v['p95']} | {v['under_2s']} |")
    lines += ["", "audio: synthesized speech fed in real time; text: the Live API's text input. "
              "screen_already_loaded: commands whose action took under 1 s (no page or 3D viewer loading from cold). "
              "model_part: end of speech to the tool call, the screen part taken out.",
              "", "| mode | words | tools | latency ms (screen part) | said | ok |", "|---|---|---|---|---|---|"]
    for r in log:
        lat = "" if r["latency_ms"] is None else f"{r['latency_ms']} ({r.get('screen_ms', '')})"
        lines.append(f"| {r['mode']} | {r['words']} | {', '.join(x['name'] for x in r['tools'])} | {lat} | "
                     f"{r['said'][:80]} | {'yes' if r['ok'] else 'no: ' + r['why']} |")
    (OUT / f"{name}.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(summary, indent=1))
    return 0 if summary["ok"] == summary["commands"] else 1


if __name__ == "__main__":
    sys.exit(main())
