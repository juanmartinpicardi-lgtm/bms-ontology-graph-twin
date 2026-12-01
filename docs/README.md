# Docs

**Start with [`handbook.md`](handbook.md).** It covers where things stand, how we work, the remaining backlog,
decisions and lessons learned.

The rules for the look of every screen are in [`design-language.md`](design-language.md).

Plans:

- [`plan-workflow-ai.md`](plan-workflow-ai.md): every workflow stage, what AI does at each, and the work packages (W0–W12).
- [`plan-delivery.md`](plan-delivery.md): the delivery wave (D0–D12, Q1, F1) and its decisions.
- [`backlog.md`](backlog.md): requirements captured from the user, with the status of each.

Using and running the app:

- [`testing-guide.md`](testing-guide.md): how to try each part, with known gaps.
- [`web-app.md`](web-app.md): the React front end and FastAPI.
- [`deploy_gcp.md`](deploy_gcp.md): Cloud Run, Cloud SQL, IAP and the deploy trigger.
- [`viewer-commands.md`](viewer-commands.md) and [`voice-and-actions.md`](voice-and-actions.md): how the agent drives the screen, and voice.
- [`accuracy.md`](accuracy.md) and [`model-cost.md`](model-cost.md): accuracy per job, and model cost.

Data:

- [`real-document-sets.md`](real-document-sets.md): the real document sets (dev sets and the held-out set).
- [`reference/`](reference/): target images and notes on submittal test sets.

Specs:

- [`spec-ai-architecture.md`](spec-ai-architecture.md): rules vs models vs people per stage, and models on Vertex AI.
- [`spec-agent.md`](spec-agent.md): the always-on agent (screen context, text and voice, screen actions, simulations).
- [`spec-memory-skills.md`](spec-memory-skills.md) and [`spec-tribal-knowledge.md`](spec-tribal-knowledge.md): memory, skills and conventions.
- [`spec-submittals-workflow.md`](spec-submittals-workflow.md): from submittals and floor plans to the graph.
- [`spec-equipment-3d.md`](spec-equipment-3d.md) and [`spec-plant-view.md`](spec-plant-view.md): the 3D and plant views.
- [`sketches.md`](sketches.md): sketches, single lines and risers as input.

Assessments:

- [`assessment-rules-vs-ai.md`](assessment-rules-vs-ai.md): where rules hold and where AI is needed.
- [`assessment-willow.md`](assessment-willow.md): Willow's ontology vs ours. Verdict: stay on Brick + REC.

`video/` holds the user's own walkthrough script. It is separate work and not part of the app.
