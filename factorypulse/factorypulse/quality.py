"""Quality analytics.

Yield is not a quality metric that lives in a quality department. Every point of
first pass yield is capacity you already paid for, so FPY moves straight into
the capacity model and into what the network can actually deliver.
"""

from __future__ import annotations

from datetime import date

from .config import TARGETS
from .dataio import OpsContext


def _d(value: str) -> date | None:
    return date.fromisoformat(value) if value else None


def fpy_by_partner_sku(ctx: OpsContext) -> list[dict]:
    """First pass yield and DPPM for every partner x SKU pairing."""
    agg: dict[tuple[str, str], dict] = {}
    for q in ctx.quality:
        key = (q["partner_id"], q["sku"])
        e = agg.setdefault(key, {"partner_id": q["partner_id"], "sku": q["sku"],
                                 "tested": 0, "failed": 0, "defects": {}})
        e["tested"] += q["units_tested"]
        e["failed"] += q["units_failed"]
        e["defects"][q["top_defect"]] = e["defects"].get(q["top_defect"], 0) + q["units_failed"]

    targets = {s["sku"]: s["target_fpy"] for s in ctx.skus}
    names = {p["partner_id"]: p["partner_name"] for p in ctx.partners}
    out = []
    for (pid, sku), e in agg.items():
        fpy = (e["tested"] - e["failed"]) / max(e["tested"], 1)
        top = max(e["defects"].items(), key=lambda kv: kv[1])[0] if e["defects"] else ""
        out.append({
            "partner_id": pid, "partner_name": names[pid], "sku": sku,
            "units_tested": e["tested"], "units_failed": e["failed"],
            "fpy": round(fpy, 4), "target_fpy": targets.get(sku, TARGETS["fpy"]),
            "fpy_gap": round(fpy - targets.get(sku, TARGETS["fpy"]), 4),
            "dppm": int((e["failed"] / max(e["tested"], 1)) * 1_000_000),
            "top_defect": top,
            "status": "PASS" if fpy >= targets.get(sku, TARGETS["fpy"]) else "BELOW TARGET",
        })
    return sorted(out, key=lambda r: r["fpy_gap"])


def fpy_by_partner(ctx: OpsContext) -> dict[str, dict]:
    agg: dict[str, dict] = {}
    for q in ctx.quality:
        e = agg.setdefault(q["partner_id"], {"tested": 0, "failed": 0})
        e["tested"] += q["units_tested"]
        e["failed"] += q["units_failed"]
    return {pid: {
        "fpy": round((e["tested"] - e["failed"]) / max(e["tested"], 1), 4),
        "dppm": int((e["failed"] / max(e["tested"], 1)) * 1_000_000),
        "units_tested": e["tested"],
    } for pid, e in agg.items()}


def fpy_trend(ctx: OpsContext) -> list[dict]:
    """Weekly FPY per partner - the line an operations review actually reads."""
    agg: dict[tuple[str, str], dict] = {}
    for q in ctx.quality:
        e = agg.setdefault((q["week"], q["partner_id"]), {"tested": 0, "failed": 0})
        e["tested"] += q["units_tested"]
        e["failed"] += q["units_failed"]
    names = {p["partner_id"]: p["partner_name"] for p in ctx.partners}
    return sorted(({
        "week": w, "partner_id": pid, "partner_name": names[pid],
        "fpy": round((e["tested"] - e["failed"]) / max(e["tested"], 1), 4),
        "units_tested": e["tested"],
    } for (w, pid), e in agg.items()), key=lambda r: (r["partner_id"], r["week"]))


def defect_pareto(ctx: OpsContext, limit: int = 6) -> list[dict]:
    """Top defect modes by failed units, with running cumulative share."""
    agg: dict[str, dict] = {}
    for q in ctx.quality:
        if not q["top_defect"]:
            continue
        e = agg.setdefault(q["top_defect"], {"defect": q["top_defect"], "failed": 0,
                                             "sites": set()})
        e["failed"] += q["units_failed"]
        e["sites"].add(q["partner_id"])
    ranked = sorted(agg.values(), key=lambda r: -r["failed"])
    total = sum(r["failed"] for r in ranked) or 1
    out, running = [], 0
    for r in ranked[:limit]:
        running += r["failed"]
        out.append({"defect": r["defect"], "failed_units": r["failed"],
                    "share": round(r["failed"] / total, 4),
                    "cumulative_share": round(running / total, 4),
                    "sites": ", ".join(sorted(r["sites"]))})
    return out


def capa_status(ctx: OpsContext, as_of: date | None = None) -> list[dict]:
    """Open and closed corrective actions with aging against the 30-day target."""
    as_of = as_of or date(2026, 4, 27)
    out = []
    for q in ctx.quality:
        if not q["capa_id"]:
            continue
        opened, closed = _d(q["capa_opened"]), _d(q["capa_closed"])
        age = ((closed or as_of) - opened).days if opened else 0
        out.append({
            "capa_id": q["capa_id"], "week": q["week"], "partner_id": q["partner_id"],
            "sku": q["sku"], "defect": q["top_defect"],
            "opened": q["capa_opened"], "closed": q["capa_closed"] or "",
            "state": "CLOSED" if closed else "OPEN",
            "age_days": age,
            "overdue": "" if closed or age <= TARGETS["capa_close_days"] else "OVERDUE",
            "units_failed": q["units_failed"],
        })
    return sorted(out, key=lambda r: (r["state"], -r["age_days"]))


def capa_responsiveness(ctx: OpsContext) -> dict[str, float]:
    """Share of a partner's CAPAs closed inside the target window (0-1)."""
    agg: dict[str, list[dict]] = {}
    for row in capa_status(ctx):
        agg.setdefault(row["partner_id"], []).append(row)
    out = {}
    for pid, rows in agg.items():
        on_time = sum(1 for r in rows
                      if r["state"] == "CLOSED" and r["age_days"] <= TARGETS["capa_close_days"])
        out[pid] = round(on_time / len(rows), 4)
    return out


def yield_loss_units(ctx: OpsContext) -> int:
    """Good units the network lost to quality escapes over the horizon."""
    return sum(q["units_failed"] for q in ctx.quality)
