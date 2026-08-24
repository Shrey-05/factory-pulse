"""Input plan prioritisation.

When key components are short, somebody has to decide which SKU gets the parts.
Doing that in a spreadsheet by seniority of whoever shouts loudest is how
launches slip. This module turns it into a repeatable, auditable rule:

  1. score every SKU on tier, lifecycle phase, commitment cover, margin, backlog
  2. walk the ranked list and consume each critical component's weekly supply
  3. record what every SKU *could* have built and which part stopped it

Backlog rolls forward, so a SKU starved this week climbs the ranking next week.
"""

from __future__ import annotations

from .config import LIFECYCLE_SCORE, PRIORITY_WEIGHTS, TIER_SCORE
from .dataio import OpsContext


def demand_by_sku(ctx: OpsContext) -> dict[tuple[str, str], dict]:
    """Aggregate regional demand up to week x SKU."""
    agg: dict[tuple[str, str], dict] = {}
    for d in ctx.demand:
        key = (d["week"], d["sku"])
        row = agg.setdefault(key, {
            "week": d["week"], "sku": d["sku"], "demand_units": 0,
            "commit_units": 0, "tier": d["priority_tier"],
        })
        row["demand_units"] += d["demand_units"]
        row["commit_units"] += d["channel_commit_units"]
    return agg


def priority_score(sku_row: dict, demand_row: dict, backlog: int,
                   max_cost: float) -> tuple[float, dict]:
    """Weighted 0-1 score. Components are returned so the call can be defended."""
    demand = max(demand_row["demand_units"], 1)
    parts = {
        "tier": TIER_SCORE.get(demand_row["tier"], 0.35),
        "lifecycle": LIFECYCLE_SCORE.get(sku_row["lifecycle_phase"], 0.5),
        "commit_coverage": min(1.0, demand_row["commit_units"] / demand),
        "margin": min(1.0, sku_row["std_cost_usd"] / max_cost),
        "backlog": min(1.0, backlog / demand),
    }
    score = sum(PRIORITY_WEIGHTS[k] * v for k, v in parts.items())
    return round(score, 4), {k: round(v, 3) for k, v in parts.items()}


def weekly_supply(ctx: OpsContext) -> dict[tuple[str, str], int]:
    """Committed component units per week, summed across qualified suppliers."""
    agg: dict[tuple[str, str], int] = {}
    for s in ctx.supply:
        key = (s["week"], s["component"])
        agg[key] = agg.get(key, 0) + s["committed_units"]
    return agg


def rank_skus(ctx: OpsContext, week: str, dmd: dict, backlog: dict,
              max_cost: float) -> list[tuple]:
    """Ranked (score, sku, demand_row, score_parts) for one week."""
    scored = []
    for sku, sku_row in ctx.sku_index.items():
        drow = dmd.get((week, sku))
        if not drow:
            continue
        score, parts = priority_score(sku_row, drow, backlog.get(sku, 0), max_cost)
        scored.append((score, sku, drow, parts))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return scored


def consume_materials(ctx: OpsContext, sku: str, need: int,
                      available: dict[str, int]) -> tuple[int, str, int]:
    """Largest build of `sku` the on-hand components support.

    Does not mutate `available` - the caller commits the draw once the capacity
    pass has decided how many units are actually placed on a line.
    """
    feasible, binding = need, "demand"
    for b in ctx.bom_for(sku):
        comp_units = available.get(b["component"], 0) // b["qty_per"]
        if comp_units < feasible:
            feasible, binding = comp_units, b["component"]
    feasible = max(0, feasible)
    return feasible, binding, max(0, need - feasible)


def draw_materials(ctx: OpsContext, sku: str, units: int,
                   available: dict[str, int]) -> list[dict]:
    """Commit the component draw for `units` and return the ledger lines."""
    lines = []
    for b in ctx.bom_for(sku):
        comp, qty = b["component"], b["qty_per"]
        consumed = units * qty
        available[comp] = available.get(comp, 0) - consumed
        lines.append({"sku": sku, "component": comp, "qty_per": qty,
                      "consumed": consumed, "remaining_after": available[comp]})
    return lines


def open_availability(ctx: OpsContext, week: str, supply: dict,
                      inventory: dict[str, int]) -> dict[str, int]:
    """Opening component position: carry-over inventory + this week's commitments."""
    available = dict(inventory)
    for (wk, comp), units in supply.items():
        if wk == week:
            available[comp] = available.get(comp, 0) + units
    return available


def build_input_plan(ctx: OpsContext) -> dict:
    """Run the material allocation across the horizon.

    Returns allocation rows (per week x SKU), a component consumption ledger and
    the ranking audit trail.
    """
    skus = ctx.sku_index
    dmd = demand_by_sku(ctx)
    supply = weekly_supply(ctx)
    max_cost = max(s["std_cost_usd"] for s in ctx.skus)

    backlog: dict[str, int] = {s["sku"]: 0 for s in ctx.skus}
    inventory: dict[str, int] = {}          # component carry-over
    allocations, ledger, ranking = [], [], []

    for week in ctx.weeks:
        available = open_availability(ctx, week, supply, inventory)
        scored = rank_skus(ctx, week, dmd, backlog, max_cost)

        for rank, (score, sku, drow, parts) in enumerate(scored, start=1):
            need = drow["demand_units"] + backlog[sku]
            feasible, binding, gap = consume_materials(ctx, sku, need, available)
            for line in draw_materials(ctx, sku, feasible, available):
                ledger.append({"week": week, **line})

            allocations.append({
                "week": week, "sku": sku, "rank": rank, "priority_score": score,
                "demand_units": drow["demand_units"], "commit_units": drow["commit_units"],
                "opening_backlog": backlog[sku], "gross_need": need,
                "material_feasible_units": feasible,
                "binding_component": binding if feasible < need else "none",
                "material_gap_units": gap if feasible < need else 0,
            })
            ranking.append({"week": week, "sku": sku, "rank": rank,
                            "score": score, **parts})

        inventory = {c: max(0, u) for c, u in available.items()}

    return {"allocations": allocations, "ledger": ledger, "ranking": ranking,
            "closing_inventory": inventory}


def component_pressure(ctx: OpsContext, plan: dict) -> list[dict]:
    """Which components actually constrained the plan, and how often."""
    counts: dict[str, dict] = {}
    for row in plan["allocations"]:
        comp = row["binding_component"]
        if comp == "none":
            continue
        entry = counts.setdefault(comp, {"component": comp, "weeks_binding": 0,
                                         "units_lost": 0, "skus": set()})
        entry["weeks_binding"] += 1
        entry["units_lost"] += row["material_gap_units"]
        entry["skus"].add(row["sku"])

    lead = {s["component"]: (s["lead_time_days"], s["qualified_sources"])
            for s in ctx.supply}
    out = []
    for comp, e in counts.items():
        lt, srcs = lead.get(comp, (0, 1))
        out.append({
            "component": comp,
            "weeks_binding": e["weeks_binding"],
            "units_lost": e["units_lost"],
            "skus_affected": ", ".join(sorted(e["skus"])),
            "lead_time_days": lt,
            "qualified_sources": srcs,
        })
    return sorted(out, key=lambda r: -r["units_lost"])
