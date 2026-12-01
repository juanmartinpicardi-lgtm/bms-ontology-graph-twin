---
name: check
description: Compare the selection with its template, the sequence of operations and the validation rules; list missing or unlinked points, low confidence and conflicts.
usage: "[item]"
version: 1
metadata:
  projectmodel:
    skills: [commissioning-checks]
    context: [equipment, point, building]
    gather: check
    answer: agent
    status: active
    locked: false
    method: human
    approved_by: project-model-team
---
# /check

## When to use

A person asks whether the selection is complete and consistent before handover: `/check` on the selected unit,
`/check AHU-2`, `/check building`.

## Instructions

Follow the skill commissioning-checks. The facts hold every check the rules ran (template, binding, class fit,
sources that disagree, SHACL rules), the sequences that apply with their gaps, and the low-confidence items.

1. One-line verdict: ready, nearly ready, or not ready, and why in a few words.
2. Findings grouped by kind, most serious first, one line each with its citation. Merge repeats ("12 points of
   VAV 1-2-81 are not on the BMS" rather than 12 lines).
3. What a person should do next, in order, and the link to the review for this item.
4. A fix you can name (a class, a link, a point) is offered as a proposal for a person to confirm, never made.

For the whole building: the totals, the units with the most failures, and the three things to do first.
Keep it under 250 words.
