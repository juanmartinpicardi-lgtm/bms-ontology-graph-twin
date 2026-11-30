"""The eval harness (plan-workflow-ai §6.3): one command per job prints accuracy, calibration and cost, model by model,
and the bake-off verdict (§6.4). Results go to reports/eval/<job>.json.

    .venv/bin/python scripts/eval.py mapper                  # rules + templates on Alpha, names_paths and names_only
    .venv/bin/python scripts/eval.py intake                  # the guided setup's readers on Troop D
    .venv/bin/python scripts/eval.py point_class             # the AI job, every model in its chain (Vertex AI)
    .venv/bin/python scripts/eval.py point_class --models argon --set troop_d
    .venv/bin/python scripts/eval.py plan_meaning            # the AI plan reader on the real dev sets' keyed sheets
    .venv/bin/python scripts/eval.py all --fit               # recompute every job's calibration, in order
    .venv/bin/python scripts/eval.py learning                # the learning loop on Alpha (scripts/learning_loop.py)
    .venv/bin/python scripts/eval.py sequence_read --models argon hydrogen --fit   # sequences vs the hand-built key
    .venv/bin/python scripts/eval.py sequence_read --fresh   # a new run: ask again, not the logged answers
    .venv/bin/python scripts/eval.py point_bind --models argon hydrogen --fit      # binding on Troop D's variations
    .venv/bin/python scripts/eval.py agent --models argon    # the agent's question set on Troop D (scoring/agent.py)
    .venv/bin/python scripts/eval.py point_class --models argon hydrogen vote   # two models vote (ai/jobs.run_vote)
    .venv/bin/python scripts/eval.py accuracy                # the accuracy page from the reports, no new runs
    .venv/bin/python scripts/eval.py point_schedule          # D3: Troop D estimate vs the submittal (saved answers)
    .venv/bin/python scripts/eval.py point_schedule --fresh  # D3: ask Opus and Argon again (Vertex AI)
    .venv/bin/python scripts/eval.py sketch_read             # D10: sketches vs their keys (saved answers, else asks)
    .venv/bin/python scripts/eval.py sketch_read --fresh --models opus argon   # D10: ask again (Vertex AI)

`all` ends with the accuracy page (scoring/accuracy.py): per job, what the machine gets right on its own and how
right its auto-accept band is, written to reports/eval/accuracy.json.

Accuracy is exact and right-or-broader (the true class or a parent). Calibration is shown raw and calibrated; the
calibrated column is held out: k-fold by equipment, each fold calibrated by a curve fitted on the others. `--fit`
then stores the curve fitted on all dev items in knowledge_model/calibration/<job>.json (version + 1 when it
changed), which the mapper and the setup load at run time. Fit in order (`all` does): the point_class questions are
the points the mapper's and the readers' calibrated confidences leave below auto-accept.

Dev sets only (Alpha, Troop D; msu_mbb and itd_d1_lab for plan_meaning). The held-out set (liberty_boe) is refused.
With PM_AI=off or no credentials the model rows are skipped and say so. Model answers are saved in data/eval/
(git-ignored) so a refit doesn't pay twice; every call is logged to llm_calls in --db.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel import calibration as cal  # noqa: E402
from projectmodel.scoring import accuracy  # noqa: E402
from projectmodel.scoring import eval as ev  # noqa: E402

ORDER = ["mapper", "intake", "point_class", "plan_meaning", "sequence_read", "point_bind"]
EXTRA = ["learning", "agent"]  # not in `all`, not calibrated jobs: the learning loop (W10), the agent (W11)
D3 = "point_schedule"          # the point schedule (iolist/evaluate.py): in `all`, offline unless --fresh
D10 = "sketch_read"            # sketches, single lines and risers (sketch/evaluate.py): in `all`, saved answers
# Q1: every other model job, scored on a small dev-set key (scoring/model_jobs.py, job_cases.py): in `all`, saved
# answers; `jobs` runs them all.
from projectmodel.scoring import job_cases  # noqa: E402
from projectmodel.scoring import model_jobs  # noqa: E402

JOBS = list(job_cases.specs())


def run_model_jobs(names: list[str], args, store) -> None:
    specs = job_cases.specs()
    for name in names:
        if args.build_key:
            print(f"  key -> {job_cases.build_key(name).relative_to(ROOT)}")
        r = model_jobs.run(specs[name], args.models, fresh=args.fresh, fit=args.fit, store=store)
        model_jobs.print_report(r)
        print(f"\n  -> {model_jobs.write(r).relative_to(ROOT)}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job", choices=[*ORDER, *EXTRA, D3, D10, *JOBS, "jobs", "all", "accuracy"])
    ap.add_argument("--build-key", action="store_true",
                    help="Q1 jobs with a built key: rebuild tests/fixtures/model_jobs/<job>.json from the dev set")
    ap.add_argument("--set", nargs="+", dest="sets", help="dev sets (default: the job's own)")
    ap.add_argument("--models", nargs="+",
                    help="point_class, plan_meaning, sequence_read: models to run (default: the job's chain and "
                         "contender)")
    ap.add_argument("--fit", action="store_true", help="store the calibration fitted on all dev items")
    ap.add_argument("--fresh", action="store_true",
                    help="point_schedule, sketch_read, sequence_read: ask the models again, not the saved answers")
    ap.add_argument("--budget", type=float, default=None,
                    help="bake-off budget, USD per 1,000 items (default: PM_BUDGET_USD_PER_1000, else no limit; "
                         "cost is always reported)")
    ap.add_argument("--max-questions", type=int, help="point_class: ask at most this many questions per set")
    ap.add_argument("--db", default=str(ROOT / "data/kg.sqlite"), help="where model calls are logged")
    args = ap.parse_args()

    budget = args.budget if args.budget is not None else cal.budget_usd_per_1000()
    store = None
    if args.job in ("point_class", "plan_meaning", "sequence_read", "point_bind", "agent", "all", "accuracy", D3, D10,
                    "jobs", *JOBS):
        from projectmodel.db.store import Store
        store = Store(args.db)
    if args.job in JOBS or args.job == "jobs":
        run_model_jobs(JOBS if args.job == "jobs" else [args.job], args, store)
        return 0
    for job in ORDER if args.job == "all" else [] if args.job in ("accuracy", D3, D10) else [args.job]:
        r = ev.evaluate(job, args.sets if args.job != "all" else None, args.models, store=store, fit=args.fit,
                        budget=budget, max_questions=args.max_questions,
                        **({"fresh": True} if args.fresh and job == "sequence_read" else {}))
        ev.print_report(r)
        print(f"\n  -> {ev.write_report(r).relative_to(ROOT)}")
    if args.job in ("all", D3):
        from projectmodel.iolist import evaluate as d3
        r = d3.run(fresh=args.fresh, store=store)
        d3.print_report(r)
        print(f"\n  -> {d3.write(r).relative_to(ROOT)}")
    if args.job in ("all", D10):
        from projectmodel.sketch import evaluate as d10
        r = d10.run(args.models if args.job == D10 else None, fresh=args.fresh, store=store)
        d10.print_report(r)
        print(f"\n  -> {d10.write(r).relative_to(ROOT)}")
    if args.job == "all":
        run_model_jobs(JOBS, args, store)
    if args.job in ("all", "accuracy", D3, D10):
        from projectmodel.ai.calls import Router
        router = Router()
        if store is not None:
            router.learn(store)  # which models this GCP project could not call, from the call log
        page = accuracy.build(not_enabled=router.not_enabled)
        accuracy.print_page(page)
        print(f"\n  -> {accuracy.write(page).relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
