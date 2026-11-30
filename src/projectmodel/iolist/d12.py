"""D3's outputs in the D12 outputs hub (src/projectmodel/outputs/, branch claude/d12-outputs-hub): the point schedule,
the order list and the estimate summary, each with its count of unconfirmed facts.

D12 lists this module in its registry's MODULES. Until D12 is merged, importing it does nothing; the plain function
for D12 is `iolist.outputs.outputs(project)` either way.
"""
from __future__ import annotations

from . import outputs as out
from .project import load

SCHEDULE_COLUMNS = [(k, h) for k, h in out.COLUMNS if k != "evidence"] + [("evidence", "Where it comes from")]


def _rows(ctx) -> tuple[dict | None, list[dict]]:
    doc = load(ctx.project)
    if doc is None:
        return None, []
    return doc, [{k: out._cell(r, k) for k, _ in SCHEDULE_COLUMNS} for r in out.schedule_rows(doc)]


def _readiness(ctx) -> tuple[int, int]:
    doc = load(ctx.project)
    if doc is None:
        return 0, 0
    rows = out.schedule_rows(doc)
    return sum(r["status"] != "confirmed" for r in rows), len(rows)


try:  # D12 present: register
    from ..outputs import Built, Output, register  # type: ignore[attr-defined]
except ImportError:  # D12 not merged yet
    register = None

if register is not None:
    def _schedule(ctx):
        doc, rows = _rows(ctx)
        if doc is None:
            return Built([], unconfirmed=0, total=0)
        sheet = ctx.sheet("point_schedule", "Point schedule", SCHEDULE_COLUMNS, rows)
        return Built(ctx.tables("point_schedule", [sheet], formats=("csv", "xlsx", "pdf")),
                     unconfirmed=sum(r["status"] != "confirmed" for r in rows), total=len(rows))

    def _order(ctx):
        doc = load(ctx.project)
        if doc is None:
            return Built([], unconfirmed=0, total=0)
        lines = [{k: out._cell(o, k) for k, _ in out.ORDER_COLUMNS} | {"status": "proposed"} for o in doc["plan"]["order"]]
        sheet = ctx.sheet("controllers_to_order", "Controllers to order", [*out.ORDER_COLUMNS, ("status", "Status")],
                          lines)
        return Built(ctx.tables("controllers_to_order", [sheet], formats=("csv", "xlsx")),
                     unconfirmed=out.unconfirmed(doc)["order"], total=len(lines))

    register(Output(id="point_schedule", title="Point schedule", package="D3", group="Estimate and I/O",
                    description="Every point each unit needs, by controller and terminal, with its source and status.",
                    formats=("csv", "xlsx", "pdf"), depends=("intake", "nodes:equipment"), build=_schedule,
                    readiness=_readiness))
    register(Output(id="controllers_to_order", title="Controllers to order", package="D3",
                    group="Estimate and I/O", description="The controllers, modules, gateways and field devices the "
                    "I/O plan needs, with quantities.", formats=("csv", "xlsx"), depends=("intake", "nodes:equipment"),
                    build=_order))
