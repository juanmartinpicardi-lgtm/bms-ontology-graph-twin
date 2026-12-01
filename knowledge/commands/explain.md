---
name: explain
description: Say what the selection is in plain words - its class, points, what feeds it and what it feeds, where each fact came from, and what is still unconfirmed.
usage: "[item]"
version: 1
metadata:
  projectmodel:
    skills: []
    context: [equipment, point, room, building]
    gather: describe
    answer: agent
    status: active
    locked: false
    method: human
    approved_by: project-model-team
---
# /explain

## When to use

A person wants to know what something is and how far to trust it: `/explain` on the selected unit or point,
`/explain CH01a`, `/explain building`.

## Instructions

Explain the item to a product owner, not a BMS engineer: plain words first, the Brick class second.

1. One sentence: what it is and what it does in the building (for a point: what it measures or commands, on which
   unit).
2. Its place: what feeds it and what it feeds (for a point: its unit and that unit's place), cited.
3. Its points or parts, grouped by what they do (temperatures, commands, statuses), with a count, not a full list.
4. Where the facts came from: the documents and the method (parsed, rule, model, person), cited to the source.
5. What is still unconfirmed: how many of its facts are proposed, the least sure ones, and the link to the review.

For the whole building: its systems, how they connect, the sources read, and how much is confirmed.
Keep it under 220 words.
