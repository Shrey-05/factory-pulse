#!/usr/bin/env python3
"""Run the full FactoryPulse pipeline.

    python3 run_pipeline.py                 # plan, score, report
    python3 run_pipeline.py --quiet         # write files only
    python3 run_pipeline.py --section plan  # one section to the console

Outputs land in ./output: an HTML dashboard, a markdown review brief and eleven
CSV extracts.
"""

from __future__ import annotations

import argparse
import sys

from factorypulse import dataio, report
from factorypulse.config import TARGETS

BAR = "-" * 78


def _pct(x: float) -> str:
    return f"{x:.1%}"


def print_plan(bundle: dict) -> None:
    s = bundle["summary"]
    print(BAR)
    print("PRODUCTION PLAN")
    print(BAR)
    print(f"  demand {s['demand_units']:>10,} units     "
          f"planned {s['planned_units']:>10,} units")
    print(f"  demand coverage {_pct(s['demand_coverage']):>7}  "
          f"(target {_pct(s['coverage_target'])})     "
          f"commit coverage {_pct(s['commit_coverage']):>7}")
    print(f"  material gap {s['material_gap_units']:>10,}   "
          f"capacity gap {s['capacity_gap_units']:>10,}   "
          f"backlog out {s['closing_backlog_units']:>10,}")
    print(f"  revenue at risk  ${s['revenue_at_risk_usd']:,.0f} at standard cost")
    print()
    print(f"  {'program':<16}{'phase':<10}{'demand':>10}{'planned':>10}"
          f"{'coverage':>10}{'commit':>9}")
    for p in bundle["programs"]:
        print(f"  {p['program']:<16}{p['lifecycle_phase']:<10}{p['demand_units']:>10,}"
              f"{p['planned_units']:>10,}{_pct(p['demand_coverage']):>10}"
              f"{_pct(p['commit_coverage']):>9}")
    print()
    print("  binding constraints")
    for c in bundle["constraint_mix"]:
        print(f"    {c['constraint']:<26}{c['sku_weeks']:>4} SKU-weeks"
              f"{c['units_short']:>12,} units short")
    print()


def print_capacity(bundle: dict) -> None:
    print(BAR)
    print("PRODUCTION CAPACITY")
    print(BAR)
    print(f"  {'partner':<24}{'site':<16}{'avg load':>10}{'peak':>8}"
          f"{'peak week':>12}{'units':>12}")
    for b in bundle["bottlenecks"]:
        flag = "  <- no headroom" if b["avg_utilisation"] > TARGETS["utilisation_high"] else ""
        print(f"  {b['partner_name']:<24}{b['site']:<16}{_pct(b['avg_utilisation']):>10}"
              f"{_pct(b['peak_utilisation']):>8}{b['peak_week']:>12}"
              f"{b['total_units']:>12,}{flag}")
    print()


def print_npi(bundle: dict) -> None:
    print(BAR)
    print("NEW PRODUCT LAUNCH READINESS")
    print(BAR)
    for r in bundle["readiness"]:
        print(f"  {r['program']:<16}{r['current_phase']:<9}{r['phase_state']:<14}"
              f"index {r['readiness_index']:.2f}  {r['status']}")
        print(f"      launch {r['planned_launch']} -> exposed {r['exposed_launch']}"
              f"   open exit criteria: {r['open_exit_criteria']}")
        for risk in r["risks"]:
            print(f"      - {risk}")
    print()


def print_partners(bundle: dict) -> None:
    print(BAR)
    print("MANUFACTURING PARTNER SCORECARDS")
    print(BAR)
    print(f"  {'partner':<24}{'grade':>6}{'score':>8}{'FPY':>8}{'DPPM':>9}"
          f"{'OTIF':>8}{'load':>8}")
    for c in bundle["scorecards"]:
        print(f"  {c['partner_name']:<24}{c['grade']:>6}{c['score']:>8.3f}"
              f"{_pct(c['fpy']):>8}{c['dppm']:>9,}{_pct(c['otif']):>8}"
              f"{_pct(c['avg_utilisation']):>8}")
        for f in c["flags"]:
            print(f"      - {f}")
    print()


def print_supply(bundle: dict) -> None:
    print(BAR)
    print("SUPPLY CHAIN DESIGN RISK")
    print(BAR)
    for r in bundle["risk"][:6]:
        print(f"  {r['component']:<12}{r['risk_band']:<8}sources {r['qualified_sources']}"
              f"   lead {r['max_lead_time_days']:>3}d   coverage {r['coverage_ratio']:.2f}")
        print(f"      {'; '.join(r['drivers'])}")
    print()
    print("  component volume by region: " + ", ".join(
        f"{r['region']} {_pct(r['share'])}" for r in bundle["regions"]))
    print()


def print_delivery(bundle: dict) -> None:
    d = bundle["delivery_summary"]
    print(BAR)
    print("DELIVERY TIMELINES AND AVAILABILITY")
    print(BAR)
    print(f"  OTIF {_pct(d['otif'])} (target {_pct(d['otif_target'])})   "
          f"on time {_pct(d['on_time_rate'])}   in full {_pct(d['in_full_rate'])}   "
          f"fill {_pct(d['fill_rate'])}")
    print(f"  late lines {d['late_lines']} of {d['shipment_lines']}   "
          f"avg slip when late {d['avg_slip_days_when_late']}d   "
          f"worst {d['worst_slip_days']}d   units short {d['units_short']:,}")
    print()
    for a in bundle["availability"]:
        print(f"  {a['sku']:<14}{a['lifecycle_phase']:<9}fill {_pct(a['fill_rate']):>7}"
              f"   OTIF {_pct(a['otif']):>6}   avg slip {a['avg_slip_days']:>4}d   {a['status']}")
    print()


def print_actions(bundle: dict) -> None:
    print(BAR)
    print("ACTION REGISTER")
    print(BAR)
    for a in bundle["actions"]:
        print(f"  {a['id']}  [{a['severity']:<6}] {a['type']}: {a['subject']}")
        print(f"      {a['detail']}")
        print(f"      -> {a['action']}")
    print()


SECTIONS = {
    "plan": print_plan,
    "capacity": print_capacity,
    "npi": print_npi,
    "partners": print_partners,
    "supply": print_supply,
    "delivery": print_delivery,
    "actions": print_actions,
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="FactoryPulse operations pipeline")
    ap.add_argument("--section", choices=sorted(SECTIONS), action="append",
                    help="print only these sections (repeatable)")
    ap.add_argument("--quiet", action="store_true", help="write files, print nothing")
    ap.add_argument("--no-write", action="store_true", help="console only, write nothing")
    args = ap.parse_args(argv)

    ctx = dataio.load_context()
    bundle = report.build_bundle(ctx)

    if not args.quiet:
        print()
        print(f"FactoryPulse  |  horizon {ctx.weeks[0]} to {ctx.weeks[-1]}  |  "
              f"{len(ctx.skus)} SKUs  |  {len(ctx.partners)} manufacturing partners")
        print()
        for name in (args.section or list(SECTIONS)):
            SECTIONS[name](bundle)

    if not args.no_write:
        written = report.write_all(ctx, bundle)
        if not args.quiet:
            print(BAR)
            print("OUTPUTS")
            print(BAR)
            for path in written:
                print(f"  {path}")
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
