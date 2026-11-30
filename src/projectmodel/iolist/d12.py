"""D3's outputs in the D12 outputs hub (src/projectmodel/outputs/, PR #66): the point schedule, the I/O plan and the
controllers to order, each with its count of unconfirmed facts, as registry.py's docstring asks.

D12's registry imports this module once "projectmodel.iolist.d12" is in its MODULES. Until D12 is merged, importing it
does nothing; the plain function for D12 is `iolist.outputs.outputs(project)` either way.

The schedule lives in the project's I/O plan document (data/iolist/, iolist/project.py), not in the graph, so
`depends` names the setup and the equipment it is built from; the hub's staleness does not see an edit made on the
point schedule page until the next rebuild there.
"""
from __future__ import annotations

import json

from . import outputs as out
from .project import load

SCHEDULE_COLUMNS = out.COLUMNS
DEVICE_COLUMNS = [("name", "Device"), ("role", "Role"), ("model", "Model"), ("manufacturer", "Manufacturer"),
                  ("units", "Units"), ("parent", "On"), ("trunk", "Trunk"), ("used", "I/O used"), ("free", "I/O free"),
                  ("spare", "Spare kept"), ("status", "Status")]
DEPENDS = ("intake", "nodes:equipment")


def schedule_rows(doc: dict) -> list[dict]:
    return [{k: out._cell(r, k) for k, _ in SCHEDULE_COLUMNS} | {"status": r["status"]}
            for r in out.schedule_rows(doc)]


def _confirmed_units(doc: dict) -> set[str]:
    """Units whose every schedule row is confirmed: what they need is settled."""
    rows = out.schedule_rows(doc)
    return {r["unit"] for r in rows} - {r["unit"] for r in rows if r["status"] != "confirmed"}


def order_rows(doc: dict) -> list[dict]:
    done = _confirmed_units(doc)
    return [{k: out._cell(o, k) for k, _ in out.ORDER_COLUMNS}
            | {"status": "confirmed" if o["for"] and set(o["for"]) <= done else "proposed"}
            for o in doc["plan"]["order"]]


def device_rows(doc: dict) -> list[dict]:
    done = _confirmed_units(doc)
    fmt = lambda d: ", ".join(f"{v} {k.upper()}" for k, v in (d or {}).items()) or "–"  # noqa: E731
    return [{"name": d["name"], "role": d["role"], "model": d["model"], "manufacturer": d["manufacturer"],
             "units": ", ".join(d["units"]), "parent": d.get("parent") or "", "trunk": d.get("trunk") or "",
             "used": fmt(d["used"]), "free": fmt(d["free"]), "spare": fmt(d["spare"]),
             "status": "confirmed" if d["units"] and set(d["units"]) <= done else "proposed"}
            for d in doc["plan"]["devices"]]


def _counts(rows: list[dict]) -> tuple[int, int]:
    return sum(r["status"] != "confirmed" for r in rows), len(rows)


try:  # D12 present: register
    from ..outputs import Built, Output, register  # type: ignore[attr-defined]
except ImportError:  # D12 not merged yet
    register = None

if register is not None:
    def _available(ctx) -> str | None:
        return None if load(ctx.project) else "no point schedule yet: build it on the Point schedule page"

    def _with(fn):
        def counted(ctx):
            doc = load(ctx.project)
            return _counts(fn(doc)) if doc else None
        return counted

    def _schedule(ctx):
        doc = load(ctx.project)
        rows = schedule_rows(doc)
        sheet = ctx.sheet("point_schedule", "Point schedule", SCHEDULE_COLUMNS, rows)
        n, t = _counts(rows)
        return Built(ctx.tables("point_schedule", [sheet], formats=("csv", "xlsx", "pdf")), unconfirmed=n, total=t)

    def _io_plan(ctx):
        doc = load(ctx.project)
        rows = device_rows(doc)
        sheet = ctx.sheet("io_plan", "I/O plan", DEVICE_COLUMNS, rows)
        files = ctx.tables("io_plan", [sheet], formats=("csv", "xlsx", "pdf"))
        files.append(ctx.file("estimate_summary.json", json.dumps(out.summary(doc), indent=1, ensure_ascii=False),
                              "Estimate summary (JSON)"))
        n, t = _counts(rows)
        return Built(files, unconfirmed=n, total=t)

    def _order(ctx):
        doc = load(ctx.project)
        rows = order_rows(doc)
        sheet = ctx.sheet("controllers_to_order", "Controllers to order", [*out.ORDER_COLUMNS, ("status", "Status")],
                          rows)
        n, t = _counts(rows)
        return Built(ctx.tables("controllers_to_order", [sheet], formats=("csv", "xlsx")), unconfirmed=n, total=t)

    register(Output(id="point_schedule", title="Point schedule", package="D3", group="Estimate and I/O",
                    description="Every point each unit needs, by controller and terminal, with its source and status.",
                    formats=("csv", "xlsx", "pdf"), depends=DEPENDS, build=_schedule, available=_available,
                    readiness=_with(schedule_rows), order=30))
    register(Output(id="io_plan", title="I/O plan", package="D3", group="Estimate and I/O",
                    description="Each controller, module and gateway with the I/O it uses, keeps free and keeps "
                                "spare, and the estimate summary.", formats=("csv", "xlsx", "pdf", "json"),
                    depends=DEPENDS, build=_io_plan, available=_available, readiness=_with(device_rows), order=31))
    register(Output(id="controllers_to_order", title="Controllers to order", package="D3",
                    group="Estimate and I/O", description="The controllers, modules, gateways and field devices the "
                    "I/O plan needs, with quantities.", formats=("csv", "xlsx"), depends=DEPENDS, build=_order,
                    available=_available, readiness=_with(order_rows), order=32))
