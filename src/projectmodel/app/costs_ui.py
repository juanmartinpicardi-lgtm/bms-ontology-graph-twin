"""What the models cost, shown in the app: small pieces for the project header, the project cards, the setup steps
and the agent dock. All numbers come from projectmodel/costs.py (the `llm_calls` log); this file only draws them.
Cost is shown, never capped."""

from __future__ import annotations

import streamlit as st

from projectmodel.costs import BuildingCost, Line, building_cost, fmt_cost, fmt_time


def _table(lines: list[Line], name: str) -> None:
    st.dataframe([{name: ln.label, "Calls": ln.calls, "Cost": fmt_cost(ln.cost_usd), "Time": fmt_time(ln.seconds)}
                  for ln in lines], hide_index=True, width="stretch")


def breakdown(c: BuildingCost) -> None:
    """The total, then the split per setup step, per job and per model."""
    st.markdown(f"**{fmt_cost(c.cost_usd)}** in {c.calls} model call{'s' if c.calls != 1 else ''}, "
                f"{fmt_time(c.seconds)} of model time")
    if c.per_1000_points is not None:
        st.caption(f"{fmt_cost(c.per_1000_points)} per 1,000 points ({c.points:,} points)")
    if c.failed:
        st.caption(f"{c.failed} call{'s' if c.failed != 1 else ''} failed (logged, and counted above)")
    st.markdown("**Per step**")
    _table(c.by_step, "Step")
    st.markdown("**Per job**")
    _table(c.by_job, "Job")
    st.markdown("**Per model**")
    _table(c.by_model, "Model")
    st.caption("Read from the call log, so it matches it to the cent. Cost is shown here, never capped.")


def header_cost(store, building: str) -> None:
    """In the project header: the building's model cost, and its split in a popover. Nothing when no model was called
    (a rules-only building)."""
    c = building_cost(store, building)
    if not c.calls:
        return
    with st.popover(f"{fmt_cost(c.cost_usd)} model cost", icon=":material/payments:", width="content",
                    help="What the models cost for this building: per step, per job, per model"):
        breakdown(c)


def card_items(c: BuildingCost | None) -> list[tuple[str, str]]:
    """The cost numbers for a project card's grid."""
    if c is None or not c.calls:
        return [("Model cost", "$0")]
    items = [("Model cost", fmt_cost(c.cost_usd))]
    if c.per_1000_points is not None:
        items.append(("Per 1,000 points", fmt_cost(c.per_1000_points)))
    return items


def step_line(store, building: str, step_id: str, n_files: int) -> None:
    """Under a setup step: what reading it cost, e.g. "Read 5 files · 41 calls, $0.31, 2 min"."""
    line = building_cost(store, building).step(step_id)
    st.caption(f":material/payments: Read {n_files} file{'s' if n_files != 1 else ''} · {line.summary}")
