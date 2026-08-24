"""Factory operations planning engine.

The weekly loop mirrors how a real production plan gets committed:

    demand + backlog
        -> prioritised input plan (which SKU gets the constrained parts)
        -> material-feasible units
        -> line loading across qualified manufacturing partners
        -> committed build plan, with the binding constraint recorded per line

Every planned unit carries the reason it exists and every missing unit carries
the reason it does not: material, capacity, or simply no demand. That single
field is what turns a plan into an argument you can win in a review meeting.
"""

from __future__ import annotations

from .capacity import partner_capacity, sku_rate
from .config import SOURCING_POLICY, TARGETS
from .dataio import OpsContext
from .input_plan import (consume_materials, demand_by_sku, draw_materials,
                         open_availability, rank_skus, weekly_supply)


def _partner_preference(ctx: OpsContext, sku: str) -> list[dict]:
    """Qualified partners for a SKU, best yield-per-second first.

    Loading the most efficient qualified site first is the cheapest lever there
    is: same parts, same demand, more good units out the door.
    """
    quals = [q for q in ctx.qualification if q["sku"] == sku]
    return sorted(quals, key=lambda q: -(q["line_yield"] / q["cycle_time_sec"]))


def run_plan(ctx: OpsContext) -> dict:
    """Produce the committed weekly production plan for the horizon."""
    dmd = demand_by_sku(ctx)
    supply = weekly_supply(ctx)
    caps = partner_capacity(ctx)
    max_cost = max(s["std_cost_usd"] for s in ctx.skus)

    backlog = {s["sku"]: 0 for s in ctx.skus}
    inventory: dict[str, int] = {}
    plan_rows, sku_rows, ledger = [], [], []

    for week in ctx.weeks:
        available = open_availability(ctx, week, supply, inventory)
        line_seconds_left = {pid: c.line_seconds for pid, c in caps.items()}
        scored = rank_skus(ctx, week, dmd, backlog, max_cost)

        for rank, (score, sku, drow, _parts) in enumerate(scored, start=1):
            need = drow["demand_units"] + backlog[sku]
            feasible, binding_component, material_gap = consume_materials(
                ctx, sku, need, available)

            placed = 0
            # sourcing floors first: the second source only stays qualified if
            # it keeps building, so it gets its share before the fastest line does
            for pid, share in SOURCING_POLICY.get(sku, {}).items():
                rate = sku_rate(ctx, pid, sku)
                if rate <= 0:
                    continue
                target = int(feasible * share)
                units = min(target, int(line_seconds_left[pid] * rate), feasible - placed)
                if units <= 0:
                    continue
                seconds_used = units / rate
                line_seconds_left[pid] -= seconds_used
                placed += units
                plan_rows.append({
                    "week": week, "sku": sku, "partner_id": pid,
                    "partner_name": caps[pid].partner_name, "site": caps[pid].site,
                    "planned_units": units,
                    "line_seconds_used": round(seconds_used, 1),
                    "cycle_time_sec": next(q["cycle_time_sec"] for q in ctx.qualification
                                           if q["partner_id"] == pid and q["sku"] == sku),
                    "line_yield": next(q["line_yield"] for q in ctx.qualification
                                       if q["partner_id"] == pid and q["sku"] == sku),
                    "allocation_reason": "dual-source floor",
                })

            for qual in _partner_preference(ctx, sku):
                if placed >= feasible:
                    break
                pid = qual["partner_id"]
                rate = sku_rate(ctx, pid, sku)
                if rate <= 0:
                    continue
                can_build = int(line_seconds_left[pid] * rate)
                units = min(can_build, feasible - placed)
                if units <= 0:
                    continue
                seconds_used = units / rate
                line_seconds_left[pid] -= seconds_used
                placed += units
                plan_rows.append({
                    "week": week, "sku": sku, "partner_id": pid,
                    "partner_name": caps[pid].partner_name, "site": caps[pid].site,
                    "planned_units": units,
                    "line_seconds_used": round(seconds_used, 1),
                    "cycle_time_sec": qual["cycle_time_sec"],
                    "line_yield": qual["line_yield"],
                    "allocation_reason": "efficiency load",
                })

            for line in draw_materials(ctx, sku, placed, available):
                ledger.append({"week": week, **line})

            capacity_gap = max(0, feasible - placed)
            if material_gap > 0 and material_gap >= capacity_gap:
                constraint = f"material:{binding_component}"
            elif capacity_gap > 0:
                constraint = "capacity"
            else:
                constraint = "demand"

            closing_backlog = max(0, need - placed)
            sku_rows.append({
                "week": week, "sku": sku, "rank": rank, "priority_score": score,
                "program": ctx.sku_index[sku]["program"],
                "lifecycle_phase": ctx.sku_index[sku]["lifecycle_phase"],
                "demand_units": drow["demand_units"],
                "commit_units": drow["commit_units"],
                "opening_backlog": backlog[sku],
                "gross_need": need,
                "material_feasible_units": feasible,
                "planned_units": placed,
                "material_gap_units": material_gap,
                "capacity_gap_units": capacity_gap,
                "closing_backlog": closing_backlog,
                "binding_constraint": constraint,
                "demand_coverage": round(placed / max(drow["demand_units"], 1), 4),
                "commit_coverage": round(placed / max(drow["commit_units"], 1), 4),
                "revenue_at_risk_usd": round(
                    (need - placed) * ctx.sku_index[sku]["std_cost_usd"], 2),
            })
            backlog[sku] = closing_backlog

        inventory = {c: max(0, u) for c, u in available.items()}

    return {
        "plan": plan_rows,
        "sku_plan": sku_rows,
        "ledger": ledger,
        "closing_backlog": backlog,
        "closing_inventory": inventory,
    }


def plan_summary(result: dict) -> dict:
    """Headline numbers for the operations review."""
    rows = result["sku_plan"]
    demand = sum(r["demand_units"] for r in rows)
    commit = sum(r["commit_units"] for r in rows)
    planned = sum(r["planned_units"] for r in rows)
    mat_gap = sum(r["material_gap_units"] for r in rows)
    cap_gap = sum(r["capacity_gap_units"] for r in rows)
    return {
        "weeks": len({r["week"] for r in rows}),
        "skus": len({r["sku"] for r in rows}),
        "demand_units": demand,
        "commit_units": commit,
        "planned_units": planned,
        "demand_coverage": round(planned / max(demand, 1), 4),
        "commit_coverage": round(planned / max(commit, 1), 4),
        "material_gap_units": mat_gap,
        "capacity_gap_units": cap_gap,
        "closing_backlog_units": sum(result["closing_backlog"].values()),
        "revenue_at_risk_usd": round(sum(r["revenue_at_risk_usd"] for r in rows), 2),
        "coverage_target": TARGETS["demand_coverage"],
        "coverage_vs_target": round(
            planned / max(demand, 1) - TARGETS["demand_coverage"], 4),
    }


def program_view(result: dict) -> list[dict]:
    """Roll the plan up to program level - how launches actually get reviewed."""
    agg: dict[str, dict] = {}
    for r in result["sku_plan"]:
        e = agg.setdefault(r["program"], {
            "program": r["program"], "lifecycle_phase": r["lifecycle_phase"],
            "demand_units": 0, "commit_units": 0, "planned_units": 0,
            "material_gap_units": 0, "capacity_gap_units": 0,
            "revenue_at_risk_usd": 0.0,
        })
        for k in ("demand_units", "commit_units", "planned_units",
                  "material_gap_units", "capacity_gap_units", "revenue_at_risk_usd"):
            e[k] += r[k]
    out = []
    for e in agg.values():
        e["demand_coverage"] = round(e["planned_units"] / max(e["demand_units"], 1), 4)
        e["commit_coverage"] = round(e["planned_units"] / max(e["commit_units"], 1), 4)
        e["revenue_at_risk_usd"] = round(e["revenue_at_risk_usd"], 2)
        out.append(e)
    return sorted(out, key=lambda r: r["demand_coverage"])


def weekly_view(result: dict) -> list[dict]:
    agg: dict[str, dict] = {}
    for r in result["sku_plan"]:
        e = agg.setdefault(r["week"], {"week": r["week"], "demand_units": 0,
                                       "planned_units": 0, "backlog_units": 0})
        e["demand_units"] += r["demand_units"]
        e["planned_units"] += r["planned_units"]
        e["backlog_units"] += r["closing_backlog"]
    out = []
    for e in agg.values():
        e["demand_coverage"] = round(e["planned_units"] / max(e["demand_units"], 1), 4)
        out.append(e)
    return sorted(out, key=lambda r: r["week"])


def constraint_mix(result: dict) -> list[dict]:
    """How many SKU-weeks each constraint owns, and the units behind it."""
    agg: dict[str, dict] = {}
    for r in result["sku_plan"]:
        key = r["binding_constraint"]
        e = agg.setdefault(key, {"constraint": key, "sku_weeks": 0, "units_short": 0})
        e["sku_weeks"] += 1
        e["units_short"] += r["gross_need"] - r["planned_units"]
    return sorted(agg.values(), key=lambda r: -r["units_short"])
