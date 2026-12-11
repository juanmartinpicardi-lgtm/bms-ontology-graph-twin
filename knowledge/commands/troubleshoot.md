---
name: troubleshoot
description: Walk the chain that serves the selection (zone, terminal unit, air handler, plant, machines) and say which link to check first.
usage: "[symptom] [item]"
version: 2
metadata:
  projectmodel:
    skills: [troubleshoot-symptom]
    context: [equipment, point, room, building]
    gather: chain
    answer: agent
    status: active
    locked: false
    method: human
    approved_by: project-model-team
---
# /troubleshoot

## When to use

A person has a symptom (too warm, too cold, humid, stuffy, noisy, an alarm) on the selected zone or unit, or names
one: `/troubleshoot too cold`, `/troubleshoot room 335 too warm`, `/troubleshoot AHU-2`.

## Instructions

Follow the skill troubleshoot-symptom. The facts hold the chain walked by rules from the selected unit up to the
plant: each link with its class, how sure the graph is, the checks that fail and the required points it lacks.

1. Start with one sentence: the link to check first and why, for this symptom. When no symptom was given, say so
   and give the link most likely to cause trouble. When the facts carry `operating` (values, simulated), that
   sentence is the likely cause and the readings that prove it; follow the skill's "With operating values".
2. Then the chain, one line per link, from the zone to the machines, each cited with its trust word.
3. Then what to check on site, cheapest first.
4. When the chain is broken (no air handler or plant found), say which link is missing in the graph.
5. When a fix in the graph is clear (a wrong class, a missing feeds link), offer it as a proposal; never say it is
   fixed.
6. When one link is clearly the one to look at, `focus` the view on it (on a page with a 3D view). On the digital
   twin with operating values the walk is already drawn and the cause selected: do not call focus there.

Keep it under 200 words unless the person asked for detail. Asked by voice, the gist must work read aloud: the
cause first, then two or three steps.
