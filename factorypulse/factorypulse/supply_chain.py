"""Supply chain design and structural risk.

Weekly firefighting hides structural problems. Three of them show up here:

  * sourcing depth - how many qualified suppliers actually exist for a part
  * lead-time exposure - parts whose lead time runs past the planning horizon,
    which means today's decisions are already locked
  * concentration - how much of a commodity sits in one region or one supplier,
    measured with a Herfindahl-Hirschman index

The output is a ranked risk register, not a dashboard tile, because each line
needs an owner and a decision.
"""

from __future__ import annotations

from .config import PLANNING_HORIZON_WEEKS, RISK
from .dataio import OpsContext


def supplier_footprint(ctx: OpsContext) -> list[dict]:
    """Committed volume by component and supplier across the horizon."""
    agg: dict[tuple[str, str], dict] = {}
    for s in ctx.supply:
        key = (s["component"], s["supplier"])
        e = agg.setdefault(key, {
            "component": s["component"], "supplier": s["supplier"],
            "supplier_region": s["supplier_region"], "committed_units": 0,
            "lead_time_days": s["lead_time_days"],
            "qualified_sources": s["qualified_sources"],
        })
        e["committed_units"] += s["committed_units"]
    return sorted(agg.values(), key=lambda r: (r["component"], -r["committed_units"]))


def _hhi(shares: list[float]) -> float:
    return round(sum(sh * sh for sh in shares), 4)


def component_risk(ctx: OpsContext, plan_result: dict) -> list[dict]:
    """Risk register per component, scored 0-1 (higher = more exposed)."""
    footprint = supplier_footprint(ctx)
    by_component: dict[str, list[dict]] = {}
    for row in footprint:
        by_component.setdefault(row["component"], []).append(row)

    # which components are used by which SKUs, and how much the plan consumes
    used_by: dict[str, set[str]] = {}
    for b in ctx.bom:
        used_by.setdefault(b["component"], set()).add(b["sku"])
    consumed: dict[str, int] = {}
    for line in plan_result["ledger"]:
        consumed[line["component"]] = consumed.get(line["component"], 0) + line["consumed"]

    binding: dict[str, int] = {}
    for r in plan_result["sku_plan"]:
        if r["binding_constraint"].startswith("material:"):
            comp = r["binding_constraint"].split(":", 1)[1]
            binding[comp] = binding.get(comp, 0) + 1

    horizon_days = PLANNING_HORIZON_WEEKS * 7
    rows = []
    for comp, suppliers in by_component.items():
        total = sum(s["committed_units"] for s in suppliers) or 1
        hhi = _hhi([s["committed_units"] / total for s in suppliers])
        regions = {s["supplier_region"] for s in suppliers}
        lead = max(s["lead_time_days"] for s in suppliers)
        sources = len(suppliers)

        score = 0.0
        drivers = []
        if sources == 1:
            score += RISK["single_source_penalty"]
            drivers.append("single qualified source")
        if lead > RISK["long_lead_days"]:
            score += 0.25
            drivers.append(f"{lead}-day lead time")
        if lead > horizon_days:
            score += 0.10
            drivers.append("lead time exceeds the planning horizon")
        if len(regions) == 1:
            score += 0.12
            drivers.append(f"all volume in {list(regions)[0]}")
        if hhi > RISK["concentration_hhi_warn"] and sources > 1:
            score += 0.08
            drivers.append(f"concentration HHI {hhi}")
        if binding.get(comp):
            score += 0.15
            drivers.append(f"constrained the plan in {binding[comp]} SKU-weeks")

        rows.append({
            "component": comp,
            "qualified_sources": sources,
            "suppliers": ", ".join(sorted(s["supplier"] for s in suppliers)),
            "regions": ", ".join(sorted(regions)),
            "max_lead_time_days": lead,
            "hhi": hhi,
            "committed_units": total,
            "planned_consumption": consumed.get(comp, 0),
            "coverage_ratio": round(total / max(consumed.get(comp, 1), 1), 3),
            "skus_affected": len(used_by.get(comp, set())),
            "weeks_binding": binding.get(comp, 0),
            "risk_score": round(min(1.0, score), 4),
            "risk_band": "HIGH" if score >= 0.6 else "MEDIUM" if score >= 0.35 else "LOW",
            "drivers": drivers,
        })
    return sorted(rows, key=lambda r: -r["risk_score"])


def regional_concentration(ctx: OpsContext) -> list[dict]:
    """Where component volume physically comes from."""
    agg: dict[str, int] = {}
    for s in ctx.supply:
        agg[s["supplier_region"]] = agg.get(s["supplier_region"], 0) + s["committed_units"]
    total = sum(agg.values()) or 1
    rows = [{"region": r, "committed_units": u, "share": round(u / total, 4)}
            for r, u in agg.items()]
    return sorted(rows, key=lambda r: -r["share"])


def assembly_footprint(ctx: OpsContext, plan_result: dict) -> list[dict]:
    """Where units are actually assembled - the other half of network design."""
    agg: dict[str, dict] = {}
    for r in plan_result["plan"]:
        e = agg.setdefault(r["partner_id"], {
            "partner_id": r["partner_id"], "partner_name": r["partner_name"],
            "site": r["site"], "units": 0,
        })
        e["units"] += r["planned_units"]
    total = sum(e["units"] for e in agg.values()) or 1
    region = {p["partner_id"]: p["region"] for p in ctx.partners}
    rows = []
    for e in agg.values():
        e["region"] = region[e["partner_id"]]
        e["share"] = round(e["units"] / total, 4)
        rows.append(e)
    return sorted(rows, key=lambda r: -r["units"])


def network_actions(risk_rows: list[dict], regions: list[dict]) -> list[dict]:
    actions = []
    for r in risk_rows:
        if r["risk_band"] != "HIGH":
            continue
        if r["qualified_sources"] == 1:
            act = (f"Qualify a second supplier for {r['component']}; until then hold "
                   f"{RISK['buffer_weeks_target']:.0f} weeks of buffer")
        else:
            act = f"Rebalance {r['component']} volume across qualified sources"
        actions.append({
            "type": "Supply chain design",
            "subject": r["component"],
            "detail": "; ".join(r["drivers"]),
            "action": act,
            "severity": "HIGH",
        })
    top = regions[0] if regions else None
    if top and top["share"] > 0.5:
        actions.append({
            "type": "Supply chain design",
            "subject": f"Region {top['region']}",
            "detail": f"{top['share']:.0%} of committed component volume sits in one region.",
            "action": "Build a regional contingency plan for the top two commodities",
            "severity": "MEDIUM",
        })
    return actions
