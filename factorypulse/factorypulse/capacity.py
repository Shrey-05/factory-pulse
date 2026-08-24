"""Production capacity model.

Capacity is held as a shared pool of *effective line-seconds* per partner per
week rather than a fixed units-per-SKU number, because a real line trades one
SKU against another. Converting to units only happens once the mix is known.

    effective_line_seconds = lines x shifts x hours x days x 3600 x OEE
    units_per_second(sku)  = line_yield / cycle_time_sec
"""

from __future__ import annotations

from dataclasses import dataclass

from .dataio import OpsContext


@dataclass
class PartnerCapacity:
    partner_id: str
    partner_name: str
    site: str
    region: str
    line_seconds: float          # effective seconds available per week
    surge_line_seconds: float    # what labour flex can unlock at short notice
    lines: int

    @property
    def line_hours(self) -> float:
        return self.line_seconds / 3600.0


def partner_capacity(ctx: OpsContext) -> dict[str, PartnerCapacity]:
    """Weekly effective capacity pool for every manufacturing partner."""
    out: dict[str, PartnerCapacity] = {}
    for p in ctx.partners:
        raw = (p["lines"] * p["shifts_per_day"] * p["hours_per_shift"]
               * p["days_per_week"] * 3600.0)
        effective = raw * p["oee"]
        out[p["partner_id"]] = PartnerCapacity(
            partner_id=p["partner_id"],
            partner_name=p["partner_name"],
            site=p["site"],
            region=p["region"],
            line_seconds=effective,
            surge_line_seconds=effective * p["labor_flex_pct"],
            lines=p["lines"],
        )
    return out


def sku_rate(ctx: OpsContext, partner_id: str, sku: str) -> float:
    """Good units produced per effective line-second at this partner."""
    for q in ctx.qualification:
        if q["partner_id"] == partner_id and q["sku"] == sku:
            return q["line_yield"] / q["cycle_time_sec"]
    return 0.0


def dedicated_capacity(ctx: OpsContext) -> list[dict]:
    """Units per week if a partner ran a single SKU across every line.

    Used for the capacity ceiling view and for spotting SKUs whose only
    qualified source cannot physically cover the plan.
    """
    caps = partner_capacity(ctx)
    rows = []
    for q in ctx.qualification:
        cap = caps[q["partner_id"]]
        rate = q["line_yield"] / q["cycle_time_sec"]
        rows.append({
            "partner_id": q["partner_id"],
            "partner_name": cap.partner_name,
            "site": cap.site,
            "sku": q["sku"],
            "cycle_time_sec": q["cycle_time_sec"],
            "line_yield": q["line_yield"],
            "tooling_sets": q["tooling_sets"],
            "units_per_week_dedicated": int(cap.line_seconds * rate),
            "surge_units_per_week": int(cap.surge_line_seconds * rate),
        })
    return sorted(rows, key=lambda r: (r["sku"], -r["units_per_week_dedicated"]))


def network_ceiling(ctx: OpsContext) -> dict[str, int]:
    """Best-case weekly units per SKU across the whole partner network."""
    ceiling: dict[str, int] = {}
    for row in dedicated_capacity(ctx):
        ceiling[row["sku"]] = ceiling.get(row["sku"], 0) + row["units_per_week_dedicated"]
    return ceiling


def utilisation(plan_rows: list[dict], ctx: OpsContext) -> list[dict]:
    """Line-second utilisation per partner per week, from a committed plan."""
    caps = partner_capacity(ctx)
    used: dict[tuple[str, str], float] = {}
    built: dict[tuple[str, str], int] = {}
    for r in plan_rows:
        key = (r["week"], r["partner_id"])
        used[key] = used.get(key, 0.0) + r["line_seconds_used"]
        built[key] = built.get(key, 0) + r["planned_units"]

    rows = []
    for (week, pid), seconds in sorted(used.items()):
        cap = caps[pid]
        rows.append({
            "week": week,
            "partner_id": pid,
            "partner_name": cap.partner_name,
            "site": cap.site,
            "line_seconds_used": round(seconds),
            "line_seconds_available": round(cap.line_seconds),
            "utilisation": round(seconds / cap.line_seconds, 4),
            "units": built[(week, pid)],
            "idle_line_hours": round(max(0.0, cap.line_seconds - seconds) / 3600.0, 1),
        })
    return rows


def bottleneck_summary(util_rows: list[dict]) -> list[dict]:
    """Average load per site plus the single tightest week."""
    agg: dict[str, list[dict]] = {}
    for r in util_rows:
        agg.setdefault(r["partner_id"], []).append(r)
    out = []
    for pid, rows in agg.items():
        peak = max(rows, key=lambda r: r["utilisation"])
        out.append({
            "partner_id": pid,
            "partner_name": rows[0]["partner_name"],
            "site": rows[0]["site"],
            "avg_utilisation": round(sum(r["utilisation"] for r in rows) / len(rows), 4),
            "peak_utilisation": peak["utilisation"],
            "peak_week": peak["week"],
            "total_units": sum(r["units"] for r in rows),
        })
    return sorted(out, key=lambda r: -r["avg_utilisation"])
