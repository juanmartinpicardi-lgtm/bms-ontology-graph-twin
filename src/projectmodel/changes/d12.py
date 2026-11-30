"""D9's output in the D12 Outputs hub: the change list of the latest revision, in the contractor's format (CSV, Excel,
PDF), the evidence for a change order. Items not yet accepted are marked proposed inside the files; rejected items are
left out of the diff table (the hub never ships rejected facts) and stay readable on the Changes page.

An older revision's change list downloads from the Changes page (api/changes.py), built the same way.
"""
from __future__ import annotations

from ..outputs import Built, Output, register
from . import revisions as R


def _latest(ctx) -> dict | None:
    n = R.latest(ctx.store, ctx.project)
    return R.get(ctx.store, ctx.project, n) if n is not None else None


def _available(ctx) -> str | None:
    if not ctx.project.endswith(f"/{R.DOC_INPUT}"):
        return "only a building set up from its documents takes revised documents"
    return None if R.latest(ctx.store, ctx.project) is not None else \
        "no revised document uploaded yet: upload one on the Changes page"


def _readiness(ctx) -> tuple[int, int] | None:
    rev = _latest(ctx)
    if rev is None:
        return None
    return rev["decided"]["proposed"], len(rev["items"])


def build(ctx) -> Built:
    rev = _latest(ctx)
    files = R.change_list_files(ctx, rev)
    notes = [f"Revision {rev['revision']}: {rev['file']} ({rev['status'].replace('_', ' ')})."]
    return Built(files, unconfirmed=rev["decided"]["proposed"], total=len(rev["items"]), notes=notes)


register(Output(
    id="change_list", title="Change list (latest revision)", package="D9", group="Project", order=90,
    description="What the latest revised document changes in the graph, with the point schedule rows, controllers, "
                "tests, graphics and outputs it touches: the evidence for a change order.",
    formats=("csv", "xlsx", "pdf"), depends=("table:change_revisions", "table:change_items"), build=build,
    available=_available, readiness=_readiness, profile_aware=True))
