"""Delivery timelines and product availability.

Two questions get asked in every weekly review, and they are not the same
question: did it arrive when we promised (on time), and was there enough of it
(in full). OTIF only credits a shipment that clears both.
"""

from __future__ import annotations

from datetime import date

from .config import TARGETS
from .dataio import OpsContext

FULL_TOLERANCE = 0.98  # shipped ÷ promised needed to count as "in full"


def _d(value: str) -> date:
    return date.fromisoformat(value)


def shipment_detail(ctx: OpsContext) -> list[dict]:
    names = {p["partner_id"]: p["partner_name"] for p in ctx.partners}
    rows = []
    for s in ctx.shipments:
        slip = (_d(s["actual_ship_date"]) - _d(s["promised_ship_date"])).days
        fill = s["shipped_units"] / max(s["promised_units"], 1)
        on_time = slip <= 0
        in_full = fill >= FULL_TOLERANCE
        rows.append({
            "week": s["week"], "sku": s["sku"], "partner_id": s["partner_id"],
            "partner_name": names[s["partner_id"]],
            "promised_units": s["promised_units"], "shipped_units": s["shipped_units"],
            "fill_rate": round(fill, 4), "slip_days": slip,
            "on_time": on_time, "in_full": in_full, "otif": on_time and in_full,
            "shortfall_units": max(0, s["promised_units"] - s["shipped_units"]),
        })
    return rows


def _roll(rows: list[dict], key: str) -> list[dict]:
    agg: dict[str, dict] = {}
    for r in rows:
        e = agg.setdefault(r[key], {key: r[key], "lines": 0, "otif_lines": 0,
                                    "on_time_lines": 0, "promised": 0, "shipped": 0,
                                    "slip_days": 0, "shortfall": 0})
        e["lines"] += 1
        e["otif_lines"] += 1 if r["otif"] else 0
        e["on_time_lines"] += 1 if r["on_time"] else 0
        e["promised"] += r["promised_units"]
        e["shipped"] += r["shipped_units"]
        e["slip_days"] += max(0, r["slip_days"])
        e["shortfall"] += r["shortfall_units"]
    out = []
    for e in agg.values():
        e["otif"] = round(e["otif_lines"] / max(e["lines"], 1), 4)
        e["on_time_rate"] = round(e["on_time_lines"] / max(e["lines"], 1), 4)
        e["fill_rate"] = round(e["shipped"] / max(e["promised"], 1), 4)
        e["avg_slip_days"] = round(e["slip_days"] / max(e["lines"], 1), 2)
        out.append(e)
    return out


def otif_by_partner(ctx: OpsContext) -> list[dict]:
    rows = _roll(shipment_detail(ctx), "partner_id")
    names = {p["partner_id"]: p["partner_name"] for p in ctx.partners}
    for r in rows:
        r["partner_name"] = names[r["partner_id"]]
        r["status"] = "PASS" if r["otif"] >= TARGETS["otif"] else "BELOW TARGET"
    return sorted(rows, key=lambda r: r["otif"])


def otif_by_week(ctx: OpsContext) -> list[dict]:
    return sorted(_roll(shipment_detail(ctx), "week"), key=lambda r: r["week"])


def availability_by_sku(ctx: OpsContext) -> list[dict]:
    """Fill rate per SKU - the closest proxy to shelf availability."""
    rows = _roll(shipment_detail(ctx), "sku")
    phase = {s["sku"]: s["lifecycle_phase"] for s in ctx.skus}
    for r in rows:
        r["lifecycle_phase"] = phase.get(r["sku"], "")
        r["status"] = "PASS" if r["fill_rate"] >= TARGETS["fill_rate"] else "AT RISK"
    return sorted(rows, key=lambda r: r["fill_rate"])


def delivery_summary(ctx: OpsContext) -> dict:
    rows = shipment_detail(ctx)
    lines = len(rows)
    promised = sum(r["promised_units"] for r in rows)
    shipped = sum(r["shipped_units"] for r in rows)
    late = [r for r in rows if r["slip_days"] > 0]
    return {
        "shipment_lines": lines,
        "otif": round(sum(1 for r in rows if r["otif"]) / max(lines, 1), 4),
        "on_time_rate": round(sum(1 for r in rows if r["on_time"]) / max(lines, 1), 4),
        "in_full_rate": round(sum(1 for r in rows if r["in_full"]) / max(lines, 1), 4),
        "fill_rate": round(shipped / max(promised, 1), 4),
        "late_lines": len(late),
        "worst_slip_days": max((r["slip_days"] for r in rows), default=0),
        "avg_slip_days_when_late": round(
            sum(r["slip_days"] for r in late) / max(len(late), 1), 2),
        "units_short": promised - shipped,
        "otif_target": TARGETS["otif"],
        "fill_rate_target": TARGETS["fill_rate"],
    }
