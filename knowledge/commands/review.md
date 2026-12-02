---
name: review
description: Show what on the selection waits for a person, sorted by confidence, with a link to the review filtered to it.
usage: "[item]"
version: 1
metadata:
  projectmodel:
    skills: []
    context: [equipment, point, building]
    gather: review
    answer: rules
    status: active
    locked: false
    method: human
    approved_by: project-model-team
---
# /review

## When to use

A person wants to know what is left to decide on the selection: `/review`, `/review AHU-2`, `/review building`.

## Instructions

Answered by rules, with no model call: the review queue limited to the selected items (each unit, its parts and
their points, and the links that touch them), sources that disagree first, then the least sure, with the agent's
edit proposals still waiting, and a link to the Review page filtered to the same items.
