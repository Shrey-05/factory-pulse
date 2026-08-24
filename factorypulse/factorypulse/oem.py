"""OEM / manufacturing partner management.

One composite score per partner, built from four things the partner controls:
quality, delivery, capacity posture and responsiveness on corrective actions.
The sub-scores stay visible, because "you are a B" is a useless conversation and
"your OTIF is 0.87 against a 0.95 target and it is all one site" is not.
"""

from __future__ import annotations

from .capacity import bottleneck_summary, partner_capacity, utilisation
from .config import GRADE_BANDS, SCORECARD_WEIGHTS, TARGETS
from .dataio import OpsContext
from .delivery import otif_by_partner
from .quality import capa_responsiveness, fpy_by_partner


def _grade(score: float) -> str:
    for floor, letter in GRADE_BANDS:
        if score >= floor:
            return letter
    return "D"


def _capacity_posture(util: float) -> float:
    """Reward a site that is well loaded but still has recovery headroom."""
    if util <= 0:
        return 0.0
    if util > TARGETS["utilisation_high"]:
        return max(0.0, 1.0 - (util - TARGETS["utilisation_high"]) * 4)
    if util < TARGETS["utilisation_low"]:
        return 0.55 + (util / TARGETS["utilisation_low"]) * 0.25
    return 1.0


def scorecards(ctx: OpsContext, plan_result: dict) -> list[dict]:
    caps = partner_capacity(ctx)
    util_rows = utilisation(plan_result["plan"], ctx)
    load = {b["partner_id"]: b for b in bottleneck_summary(util_rows)}
    quality = fpy_by_partner(ctx)
    delivery = {d["partner_id"]: d for d in otif_by_partner(ctx)}
    capa = capa_responsiveness(ctx)

    rows = []
    for pid, cap in caps.items():
        q = quality.get(pid, {"fpy": 0.0, "dppm": 0, "units_tested": 0})
        d = delivery.get(pid, {"otif": 0.0, "fill_rate": 0.0, "avg_slip_days": 0.0})
        l = load.get(pid, {"avg_utilisation": 0.0, "peak_utilisation": 0.0,
                           "total_units": 0, "peak_week": "-"})

        sub = {
            "quality": min(1.0, q["fpy"] / TARGETS["fpy"]),
            "delivery": min(1.0, d["otif"] / TARGETS["otif"]),
            "capacity": _capacity_posture(l["avg_utilisation"]),
            "responsiveness": capa.get(pid, 1.0),
        }
        score = sum(SCORECARD_WEIGHTS[k] * v for k, v in sub.items())

        flags = []
        if q["fpy"] < TARGETS["fpy"] - 0.0005:
            flags.append(f"FPY {q['fpy']:.1%} below {TARGETS['fpy']:.0%} target")
        if d["otif"] < TARGETS["otif"]:
            flags.append(f"OTIF {d['otif']:.1%} below {TARGETS['otif']:.0%} target")
        if l["avg_utilisation"] > TARGETS["utilisation_high"]:
            flags.append(f"loaded at {l['avg_utilisation']:.0%} - no recovery headroom")
        if l["avg_utilisation"] < TARGETS["utilisation_low"] and l["total_units"] > 0:
            flags.append(f"under-loaded at {l['avg_utilisation']:.0%} - qualification at risk")
        if capa.get(pid, 1.0) < 0.6:
            flags.append("CAPA closure running past 30 days")

        rows.append({
            "partner_id": pid, "partner_name": cap.partner_name, "site": cap.site,
            "region": cap.region, "lines": cap.lines,
            "skus_qualified": len(ctx.qualified_skus(pid)),
            "fpy": q["fpy"], "dppm": q["dppm"],
            "otif": d["otif"], "fill_rate": d.get("fill_rate", 0.0),
            "avg_slip_days": d.get("avg_slip_days", 0.0),
            "avg_utilisation": l["avg_utilisation"], "peak_utilisation": l["peak_utilisation"],
            "peak_week": l["peak_week"], "planned_units": l["total_units"],
            "capa_on_time_rate": capa.get(pid, 1.0),
            "sub_scores": {k: round(v, 3) for k, v in sub.items()},
            "score": round(score, 4), "grade": _grade(score),
            "flags": flags,
        })
    return sorted(rows, key=lambda r: -r["score"])


def sourcing_actions(ctx: OpsContext, cards: list[dict]) -> list[dict]:
    """Concrete moves that come out of the scorecards."""
    actions = []
    single_source_skus: dict[str, list[str]] = {}
    for q in ctx.qualification:
        single_source_skus.setdefault(q["sku"], []).append(q["partner_id"])

    for sku, partners in sorted(single_source_skus.items()):
        if len(partners) == 1:
            actions.append({
                "type": "Second source",
                "subject": sku,
                "detail": (f"{sku} is qualified at {partners[0]} only. A line-down "
                           f"event at that site stops the SKU outright."),
                "action": f"Open a second-source qualification build for {sku}",
                "severity": "HIGH",
            })

    for c in cards:
        if c["avg_utilisation"] > TARGETS["utilisation_high"]:
            actions.append({
                "type": "Capacity",
                "subject": f"{c['partner_name']} ({c['site']})",
                "detail": (f"Average load {c['avg_utilisation']:.0%}, peaking at "
                           f"{c['peak_utilisation']:.0%} in {c['peak_week']}. "
                           f"Nothing left for recovery or upside."),
                "action": "Add a shift or shift mix to a lower-loaded qualified site",
                "severity": "HIGH",
            })
        if c["fpy"] < TARGETS["fpy"] - 0.0005:
            actions.append({
                "type": "Quality",
                "subject": f"{c['partner_name']} ({c['site']})",
                "detail": (f"FPY {c['fpy']:.1%} against a {TARGETS['fpy']:.0%} target, "
                           f"{c['dppm']:,} DPPM."),
                "action": "Hold weekly yield reviews until FPY clears target for 3 weeks",
                "severity": "HIGH" if c["fpy"] < TARGETS["fpy"] - 0.03 else "MEDIUM",
            })
        if 0 < c["avg_utilisation"] < TARGETS["utilisation_low"]:
            actions.append({
                "type": "Qualification",
                "subject": f"{c['partner_name']} ({c['site']})",
                "detail": (f"Only {c['avg_utilisation']:.0%} loaded. Skills and "
                           f"tooling decay when a qualified line sits idle."),
                "action": "Hold the dual-source volume floor and add one SKU qualification",
                "severity": "MEDIUM",
            })
    return actions
