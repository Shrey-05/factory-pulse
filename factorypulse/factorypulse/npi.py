"""New product introduction: build phases and production readiness.

A launch date is a claim about a factory, not about a calendar. This module
scores each program's readiness from what the builds actually did - exit
criteria closed, build quantity attained, schedule held, yield achieved, and
whether mass production capacity is genuinely secured - and converts a slipping
gate into the number of days the launch is exposed.

Gate sequence: EVT -> DVT -> PVT -> MP.
"""

from __future__ import annotations

from datetime import date, timedelta

from .capacity import network_ceiling
from .config import READINESS_BANDS, READINESS_WEIGHTS
from .dataio import OpsContext
from .quality import fpy_by_partner_sku

PHASE_ORDER = ["EVT", "DVT", "PVT", "MP", "MP-Dual"]
STATUS_TODAY = date(2026, 4, 27)


def _d(value: str) -> date | None:
    return date.fromisoformat(value) if value else None


def _band(score: float) -> str:
    for floor, label in READINESS_BANDS:
        if score >= floor:
            return label
    return "RED"


def build_phase_status(ctx: OpsContext, as_of: date | None = None) -> list[dict]:
    """Per-gate view: schedule slip, build attainment, exit criteria closure."""
    as_of = as_of or STATUS_TODAY
    rows = []
    for b in ctx.builds:
        p_start, p_end = _d(b["planned_start"]), _d(b["planned_end"])
        a_start, a_end = _d(b["actual_start"]), _d(b["actual_end"])
        start_slip = (a_start - p_start).days if a_start else 0
        end_slip = ((a_end or as_of) - p_end).days if a_start else 0
        if not a_start:
            state = "NOT STARTED"
        elif a_end:
            state = "COMPLETE"
        else:
            state = "IN PROGRESS"
        criteria = b["exit_criteria_closed"] / max(b["exit_criteria_total"], 1)
        rows.append({
            "program": b["program"], "phase": b["phase"], "partner_id": b["partner_id"],
            "state": state,
            "planned_start": b["planned_start"], "planned_end": b["planned_end"],
            "actual_start": b["actual_start"], "actual_end": b["actual_end"],
            "start_slip_days": start_slip,
            "end_slip_days": max(0, end_slip) if state != "COMPLETE" else end_slip,
            "planned_qty": b["planned_qty"], "actual_qty": b["actual_qty"],
            "build_attainment": round(b["actual_qty"] / max(b["planned_qty"], 1), 4),
            "exit_criteria_total": b["exit_criteria_total"],
            "exit_criteria_closed": b["exit_criteria_closed"],
            "exit_criteria_pct": round(criteria, 4),
            "open_criteria": b["exit_criteria_total"] - b["exit_criteria_closed"],
        })
    rows.sort(key=lambda r: (r["program"], PHASE_ORDER.index(r["phase"])
                             if r["phase"] in PHASE_ORDER else 99))
    return rows


def readiness(ctx: OpsContext, plan_result: dict, as_of: date | None = None) -> list[dict]:
    """Production readiness index per program, plus the exposed launch date."""
    as_of = as_of or STATUS_TODAY
    phases = build_phase_status(ctx, as_of)
    ceiling = network_ceiling(ctx)
    fpy_rows = fpy_by_partner_sku(ctx)

    programs: dict[str, list[dict]] = {}
    for p in phases:
        programs.setdefault(p["program"], []).append(p)

    sku_by_program: dict[str, list[dict]] = {}
    for s in ctx.skus:
        sku_by_program.setdefault(s["program"], []).append(s)

    # peak weekly demand per program - the number the network has to cover
    weekly: dict[tuple[str, str], int] = {}
    for r in plan_result["sku_plan"]:
        key = (r["program"], r["week"])
        weekly[key] = weekly.get(key, 0) + r["demand_units"]
    peak_demand: dict[str, int] = {}
    for (prog, _week), units in weekly.items():
        peak_demand[prog] = max(peak_demand.get(prog, 0), units)

    out = []
    for program, rows in programs.items():
        active = [r for r in rows if r["state"] != "COMPLETE"] or rows[-1:]
        current = active[0]

        criteria_score = sum(r["exit_criteria_pct"] for r in rows) / len(rows)
        attainment = [r["build_attainment"] for r in rows if r["state"] != "NOT STARTED"]
        attain_score = min(1.0, sum(attainment) / max(len(attainment), 1))
        worst_slip = max((r["end_slip_days"] for r in rows), default=0)
        schedule_score = max(0.0, 1.0 - worst_slip / 30.0)

        skus = sku_by_program.get(program, [])
        prog_fpy = [f for f in fpy_rows if f["sku"] in {s["sku"] for s in skus}]
        if prog_fpy:
            achieved = sum(f["fpy"] for f in prog_fpy) / len(prog_fpy)
            target = sum(f["target_fpy"] for f in prog_fpy) / len(prog_fpy)
            yield_score = min(1.0, achieved / max(target, 0.01))
        else:
            achieved, target, yield_score = 0.0, 0.0, 0.0

        prog_ceiling = sum(ceiling.get(s["sku"], 0) for s in skus)
        need = peak_demand.get(program, 0)
        capacity_score = min(1.0, prog_ceiling / max(need, 1))

        parts = {
            "exit_criteria": criteria_score,
            "build_attainment": attain_score,
            "schedule": schedule_score,
            "yield": yield_score,
            "capacity_secured": capacity_score,
        }
        index = sum(READINESS_WEIGHTS[k] * v for k, v in parts.items())

        launch = min((_d(s["launch_date"]) for s in skus if s["launch_date"]),
                     default=None)
        exposed = launch + timedelta(days=worst_slip) if launch else None

        risks = []
        if current["open_criteria"] > 0 and current["state"] != "COMPLETE":
            risks.append(f"{current['open_criteria']} open exit criteria at {current['phase']}")
        if current["build_attainment"] < 0.9 and current["state"] != "NOT STARTED":
            risks.append(f"{current['phase']} build at "
                         f"{current['build_attainment']:.0%} of planned quantity")
        if worst_slip > 0:
            risks.append(f"{worst_slip} day schedule slip carried into the gate")
        if yield_score < 1.0:
            risks.append(f"FPY {achieved:.1%} against a {target:.1%} gate requirement")
        if capacity_score < 1.0:
            risks.append("network capacity below peak weekly demand for this program")

        out.append({
            "program": program,
            "current_phase": current["phase"],
            "phase_state": current["state"],
            "readiness_index": round(index, 4),
            "status": _band(index),
            "components": {k: round(v, 3) for k, v in parts.items()},
            "planned_launch": launch.isoformat() if launch else "",
            "exposed_launch": exposed.isoformat() if exposed else "",
            "slip_days": worst_slip,
            "open_exit_criteria": sum(r["open_criteria"] for r in rows),
            "weekly_capacity_ceiling": prog_ceiling,
            "peak_weekly_demand": need,
            "risks": risks,
        })
    return sorted(out, key=lambda r: r["readiness_index"])


def launch_actions(readiness_rows: list[dict]) -> list[dict]:
    actions = []
    for r in readiness_rows:
        if r["status"] == "GREEN":
            continue
        severity = "HIGH" if r["status"] == "RED" else "MEDIUM"
        actions.append({
            "type": "Launch readiness",
            "subject": f"{r['program']} - {r['current_phase']}",
            "detail": "; ".join(r["risks"]) or "readiness index below gate threshold",
            "action": (f"Hold a gate review before {r['planned_launch']}; "
                       f"exposure is {r['slip_days']} days"),
            "severity": severity,
        })
    return actions
