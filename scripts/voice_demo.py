"""Rehearse the voice demo on Alpha with the real agent, typed (docs/voice-demo.md): the seven lines in order, in one
conversation, the way the voice model hands them on (lines 4 and 6 as /troubleshoot, the follow-ups to the expert,
the screen lines to the agent's screen tools). Prints what each line put on screen, the answer, model, cost and time.

    .venv/bin/python scripts/voice_demo.py            # all seven
    .venv/bin/python scripts/voice_demo.py 4 5        # only those lines (a follow-up then has no earlier turn)

Uses Claude through Vertex like the dock does; every call lands in llm_calls. The words of the answers are the
model's; what the rules decide (names, floors, values, the likely cause, the path) is tested in
tests/test_voice_demo.py without a model. The spoken side (Gemini Live choosing the tool) runs in the browser: try it
on the deployed app's twin.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.agent import commands as cm  # noqa: E402
from projectmodel.agent.chat import Agent, Event  # noqa: E402
from projectmodel.agent.context import ScreenState, chips_for, context_packet  # noqa: E402
from projectmodel.agent.projects import open_project  # noqa: E402
from projectmodel.agent_tools import GraphTools  # noqa: E402
from projectmodel.ai.calls import Router  # noqa: E402
from projectmodel.knowledge_model import load_knowledge_model  # noqa: E402
from projectmodel.memory import load_knowledge  # noqa: E402

PROJECT = "alpha/names_paths"
# (line, what is said, how the voice model hands it on: "ask" the agent, or a /command with its words)
SCRIPT = [
    (1, "Show me level 2.", ("ask", None)),
    (2, "What is air handler 2 feeding?", ("ask", None)),
    (3, "Run a simulation of air handler 2 on a hot afternoon.", ("ask", None)),
    (4, "What's wrong with chiller 2?", ("troubleshoot", "what's wrong with chiller 2")),
    (5, "How do I troubleshoot it?", ("ask", None)),
    (6, "Zone 1-2-72 is too hot. What's going on?", ("troubleshoot", "zone 1-2-72 is too hot")),
    (7, "What should I do first?", ("ask", None)),
]


def main() -> int:
    only = {int(a) for a in sys.argv[1:] if a.isdigit()}
    km = load_knowledge_model()
    store, project, docs = open_project(PROJECT, ROOT / "data/kg.sqlite")
    tools = GraphTools(store, km, project, docs)
    kb = load_knowledge(km=km)
    router = Router()
    if not router.ready:
        print(f"models are off: {router.why_not_ready()}")
        return 1
    history: list[dict] = []
    total = 0.0
    for n, said, (how, args) in SCRIPT:
        if only and n not in only:
            continue
        state = ScreenState(page="digital-twin", title="Digital twin", project=project, project_label="Alpha")
        packet = context_packet(chips_for(state), state, tools)
        agent = Agent(router, tools=tools, knowledge=kb, project=project, store=store)
        agent.source = "voice"
        ui, steps = [], []

        def on(ev: Event) -> None:
            if ev.type == "ui":
                ui.append(f"{ev.data['tool']} {ev.data.get('args')}")
            elif ev.type == "tool":
                steps.append(ev.data["name"])

        print(f"\n=== {n}. “{said}” " + "=" * max(0, 60 - len(said)))
        t0 = time.perf_counter()
        if how == "ask":
            res = agent.run(history, said, packet, emit=on, model="opus")
            text, cost, err = res.text, res.cost_usd, res.error
        else:
            ctx = cm.CommandContext(store=store, project=project, tools=tools, agent=agent, screen=state,
                                    packet=packet, person="demo", via="voice", skills=kb)
            res = cm.run_command(how, args, ctx, emit=on, history=history, model="opus")
            text, cost, err = res.text, res.cost_usd, res.error
            print(f"[/{how} {args}] target: {res.target.get('label')}")
        total += cost
        for u in ui:
            print(f"  screen: {u}")
        print(f"  tools: {', '.join(steps) or 'none'}")
        print(text.strip())
        print(f"  ({time.perf_counter() - t0:.1f} s, ${cost:.4f}){'  ERROR ' + err if err else ''}")
    print(f"\nTotal ${total:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
