# Voice demo on Alpha (the icebreaker)

Agreed 11 Dec 2026. Three use cases, seven lines, one building (Alpha, input "names and paths"), one story: CH-2's
condenser isolation valve is stuck partly closed. The chiller can't make cold enough water, so AHU-2 can't cool its
supply air, so the zones on AHU-2 with the most load run warm. Both the chiller question and the hot-zone question
end at the same valve, and the agent gets there by walking the graph.

All values are **simulated**: a demo state, not a BMS reading (`src/projectmodel/twin_states/alpha.yaml`). The
twin, the 3D views and the agent read the same numbers, and the agent says once that they are simulated.

## Before you start

- Open **Alpha › Digital twin** (whole building, realistic view). Open the agent, start a voice call.
- Speak the lines as written. Small changes are fine ("chiller two", "zone one two seventy-two").

## The script

| # | Say | On screen | The agent answers (gist) |
|---|---|---|---|
| 1 | "Show me level 2." | The twin opens Level 2; the floors above lift away | Level 2: AHU-2's zones |
| 2 | "What is air handler 2 feeding?" | Flow lines from AHU-2 on the roof to its boxes; they light up, the rest greys out | AHU-2 feeds 88 VAV boxes, all on Level 2; four run warm |
| 3 | "Run a simulation of air handler 2 on a hot afternoon." | AHU-2 opens in 3D and runs a hot afternoon at 8× | The fan speed and cooling valve climb on the pins (simulated) |
| 4 | "What's wrong with chiller 2?" | The twin goes to CH-2 in the basement | It makes 47.8 °F water against 44 °F. Its condenser water warms 16 °F instead of about 10, so too little is flowing. Its condenser valve is commanded open but its open switch says it isn't: stuck partly closed |
| 5 | "How do I troubleshoot it?" | — | Cheapest first: check the valve's actuator and end switch, stroke it by hand, check the condenser pump and flow, watch CH-2 come back to 44 °F |
| 6 | "Zone 1-2-72 is too hot. What's going on?" | The path lights up: zone 1-2-72 → AHU-2 → chilled water plant → CH-2, and CH-2 is selected | 77.9 °F against 72 with its damper 100 % open at full airflow: the box does its job. 1-2-81 and others on AHU-2 are warm too, so it's upstream. AHU-2 can't get below 59.8 °F with its valve wide open, because the water comes at 47.8 °F. Same cause as chiller 2 |
| 7 | "What should I do first?" | — | Fix CH-2's condenser valve; meanwhile bring on CH-1 or CH-3 |

## How it works

- **Names as they are said.** "chiller 2", "air handler 2", "zone 1-2-72", "zone one two seventy-two" and "zone 1 272"
  resolve by rules (`proposals.spoken`): a word for the kind of unit plus its number, or a zone by the digits of its
  box's name.
- **Floors.** Alpha has no floor tags. When every air handler's name ends in its own number, AHU-n's zones are on
  Level n (`twin_view._ahu_floors`); Level 1 is the lobby.
- **Values and findings.** `twin_state.py` builds every unit's readings from the demo state (by template slot role,
  else by point name), typical values for the rest. Fault rules on slot roles say what the values mean: a zone warm
  with its box wide open, a coil at full without reaching its setpoint, a chiller off its setpoint, a condenser
  warming too much, an isolation valve commanded open and not proven open. Each finding cites the points it read.
- **The walk.** `/troubleshoot` walks from the unit up its feeds to the plant and the plant's machines, attaches the
  findings to each link, and names the likely cause: the deepest link whose finding is its own. On the twin it
  draws that path (`trace`).
- **The agent.** Gemini Live hears the line and hands it on: screen lines to the screen tools (`show_floor`, `trace`,
  `set_view`), "what's wrong / too hot" to `/troubleshoot`, follow-ups to the expert (Claude). The expert also has
  `read_values`.

## Rehearse

```bash
.venv/bin/python -m pytest tests/test_voice_demo.py -q      # what the rules decide, no model
.venv/bin/python scripts/voice_demo.py                      # the seven lines through the real agent, typed
```

The spoken part (Gemini Live picking the tool) runs in the browser: rehearse on the deployed app with a microphone.

## Change the story

Edit `src/projectmodel/twin_states/alpha.yaml`: a unit by its name, its values by slot role or point name, its status
and note for the twin. The fault rules and the walk find the cause from the values; nothing names it.
