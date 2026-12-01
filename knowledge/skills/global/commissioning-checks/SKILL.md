---
name: commissioning-checks
description: Check that a unit (or the whole building) matches what it should be - its equipment template, its sequence of operations and the validation rules - and rank what is missing, unlinked, unsure or in conflict, the way a commissioning agent would before handover.
version: 1
metadata:
  projectmodel:
    scope: global
    applies_to: {agent: true, command: check, levels: [equipment, point, building]}
    status: active
    locked: false
    method: human
    approved_by: project-model-team
    evidence: ["docs/assessment-willow.md section 4", "src/projectmodel/agent_tools.py run_check"]
---
# Commissioning checks

Our counterpart to analytics on a running building: checks on the graph at commissioning, with no live data. It is
what `/check` runs.

## When to use

A person asks whether a unit, a system or the building is complete and consistent: "is AHU-2 set up right?",
"what is missing on the chillers?", "is this ready for handover?".

## Procedure

1. **Template.** Each unit's template (AHU, VAV, FCU, chiller, boiler, pump) lists the points it must have.
   A required point with no point is *missing*: the BMS cannot see or control that part.
2. **Binding.** Each point should be on its equipment, hosted by a controller, and a BMS object. A point on no
   equipment, or not on a controller, is *unlinked*.
3. **Class fit.** A point's class must fit its input or output type (a sensor on an analog output is wrong).
4. **Sources.** Two documents that say different things (the plans and the submittal name different rooms; the
   schedule and the BMS name different classes) are a *conflict*: a person decides, never the rules.
5. **Sequence.** The sequence of operations names points and loops; what it needs and the graph lacks is a *gap*.
   Its own gaps and contradictions (a section missing, two sections that disagree) are findings too.
6. **Validation rules.** The SHACL building rules (a VAV fed by an air handler, a sensor on a piece of equipment…).
7. **Confidence.** Proposed facts below 80% sure are *low confidence*: they wait in Review.

## Answer

- Lead with a one-line verdict: ready, nearly ready (only low-confidence items), or not ready (missing, unlinked
  or conflicting items).
- Then the findings grouped by kind, most serious first: conflicts, missing points, unlinked points, class
  misfits, sequence gaps, rule failures, low confidence. One line each, cited.
- End with what a person should do, in order, and the link to the review for this item.
- A fix you can name (a class, a missing link, a point to add) is a proposal (`propose_*`), never a change.

## Pitfalls

- A unit with no template is not "complete": say its required points are not checked.
- A sequence written for a whole class ("every VAV") applies to this unit even when it names another.
- Low confidence is not wrong: say it waits for a person, not that it is an error.
- Do not count the same failure twice when a unit and its part both report it.

## Verification

Every finding carries the check's citation (`check:…`), a node id, or a sequence or issue citation from the facts.
