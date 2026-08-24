"""Reporting layer.

Three outputs, one pipeline run:

  * CSV extracts, for anyone who is going to reopen this in a spreadsheet
  * an executive markdown brief, for the review pack
  * an HTML operations dashboard, for the wall screen in the planning room

The dashboard is laid out like a shop-floor traveler card: a stamped header
block, then the coverage grid, then the exceptions. Colour is used only to carry
status, never for decoration.
"""

from __future__ import annotations

import csv
import html
import os
from datetime import date

from . import capacity, delivery, npi, oem, planning, quality, supply_chain
from .config import TARGETS
from .dataio import OUTPUT_DIR, OpsContext, ensure_output_dir

CONSTRAINT_CLASS = {"demand": "ok", "capacity": "cap"}


def _cclass(constraint: str) -> str:
    if constraint.startswith("material:"):
        return "mat"
    return CONSTRAINT_CLASS.get(constraint, "ok")


def write_csv(rows: list[dict], path: str, columns: list[str] | None = None) -> str:
    if not rows:
        return path
    columns = columns or list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({c: r.get(c, "") for c in columns})
    return path


# --------------------------------------------------------------------------
# action register
# --------------------------------------------------------------------------

SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}


def action_register(ctx: OpsContext, result: dict, cards: list[dict],
                    readiness_rows: list[dict], risk_rows: list[dict],
                    regions: list[dict]) -> list[dict]:
    actions: list[dict] = []
    summary = planning.plan_summary(result)

    if summary["demand_coverage"] < TARGETS["demand_coverage"]:
        actions.append({
            "type": "Production plan",
            "subject": "Horizon coverage",
            "detail": (f"Plan covers {summary['demand_coverage']:.1%} of demand against a "
                       f"{TARGETS['demand_coverage']:.0%} target; "
                       f"{summary['closing_backlog_units']:,} units of backlog carried out "
                       f"of the horizon."),
            "action": "Escalate the constrained commodities and re-cut the input plan",
            "severity": "HIGH",
        })

    for prog in planning.program_view(result):
        if prog["commit_coverage"] < TARGETS["commit_coverage"]:
            actions.append({
                "type": "Commit risk",
                "subject": prog["program"],
                "detail": (f"Planned build covers {prog['commit_coverage']:.1%} of hard "
                           f"channel commitments; ${prog['revenue_at_risk_usd']:,.0f} at risk."),
                "action": "Re-phase the channel commitment or pull in component supply",
                "severity": "HIGH",
            })

    actions += npi.launch_actions(readiness_rows)
    actions += oem.sourcing_actions(ctx, cards)
    actions += supply_chain.network_actions(risk_rows, regions)

    dl = delivery.delivery_summary(ctx)
    if dl["otif"] < TARGETS["otif"]:
        actions.append({
            "type": "Delivery",
            "subject": "Network OTIF",
            "detail": (f"OTIF {dl['otif']:.1%} against a {TARGETS['otif']:.0%} target across "
                       f"{dl['shipment_lines']} shipment lines; {dl['late_lines']} late."),
            "action": "Root-cause the late lines by site and rebuild the ship calendar",
            "severity": "HIGH" if dl["otif"] < 0.85 else "MEDIUM",
        })

    for i, a in enumerate(sorted(actions, key=lambda a: SEVERITY_ORDER.get(a["severity"], 3)), 1):
        a["id"] = f"ACT-{i:02d}"
    return sorted(actions, key=lambda a: a["id"])


# --------------------------------------------------------------------------
# markdown brief
# --------------------------------------------------------------------------

def render_markdown(ctx: OpsContext, bundle: dict) -> str:
    s = bundle["summary"]
    dl = bundle["delivery_summary"]
    lines: list[str] = []
    add = lines.append

    add("# Weekly Operations Review")
    add("")
    add(f"Horizon: {ctx.weeks[0]} to {ctx.weeks[-1]} ({s['weeks']} weeks) | "
        f"{s['skus']} SKUs | {len(ctx.partners)} manufacturing partners | "
        f"generated {date.today().isoformat()}")
    add("")
    add("## 1. Where the plan stands")
    add("")
    add("| Measure | Result | Target | Status |")
    add("| --- | ---: | ---: | :---: |")
    rows = [
        ("Demand coverage", f"{s['demand_coverage']:.1%}", f"{TARGETS['demand_coverage']:.0%}",
         s["demand_coverage"] >= TARGETS["demand_coverage"]),
        ("Commit coverage", f"{s['commit_coverage']:.1%}", f"{TARGETS['commit_coverage']:.0%}",
         s["commit_coverage"] >= TARGETS["commit_coverage"]),
        ("On time in full", f"{dl['otif']:.1%}", f"{TARGETS['otif']:.0%}",
         dl["otif"] >= TARGETS["otif"]),
        ("Fill rate", f"{dl['fill_rate']:.1%}", f"{TARGETS['fill_rate']:.0%}",
         dl["fill_rate"] >= TARGETS["fill_rate"]),
        ("Network first pass yield", f"{bundle['network_fpy']:.1%}", f"{TARGETS['fpy']:.0%}",
         bundle["network_fpy"] >= TARGETS["fpy"]),
    ]
    for label, value, target, ok in rows:
        add(f"| {label} | {value} | {target} | {'PASS' if ok else 'MISS'} |")
    add("")
    add(f"Planned build {s['planned_units']:,} units against demand of {s['demand_units']:,}. "
        f"Backlog leaving the horizon is {s['closing_backlog_units']:,} units, "
        f"${s['revenue_at_risk_usd']:,.0f} at standard cost.")
    add("")

    add("## 2. What is holding the plan back")
    add("")
    add("| Binding constraint | SKU-weeks | Units short |")
    add("| --- | ---: | ---: |")
    for c in bundle["constraint_mix"]:
        add(f"| {c['constraint']} | {c['sku_weeks']} | {c['units_short']:,} |")
    add("")

    add("## 3. Production capacity and line loading")
    add("")
    add("| Partner | Site | Avg load | Peak | Peak week | Planned units |")
    add("| --- | --- | ---: | ---: | --- | ---: |")
    for b in bundle["bottlenecks"]:
        add(f"| {b['partner_name']} | {b['site']} | {b['avg_utilisation']:.0%} | "
            f"{b['peak_utilisation']:.0%} | {b['peak_week']} | {b['total_units']:,} |")
    add("")

    add("## 4. New product launch readiness")
    add("")
    add("| Program | Gate | State | Readiness | Planned launch | Exposed launch |")
    add("| --- | --- | --- | ---: | --- | --- |")
    for r in bundle["readiness"]:
        add(f"| {r['program']} | {r['current_phase']} | {r['phase_state']} | "
            f"{r['readiness_index']:.2f} {r['status']} | {r['planned_launch']} | "
            f"{r['exposed_launch']} |")
    add("")

    add("## 5. Manufacturing partner scorecards")
    add("")
    add("| Partner | Site | Grade | FPY | DPPM | OTIF | Avg load |")
    add("| --- | --- | :---: | ---: | ---: | ---: | ---: |")
    for c in bundle["scorecards"]:
        add(f"| {c['partner_name']} | {c['site']} | {c['grade']} | {c['fpy']:.1%} | "
            f"{c['dppm']:,} | {c['otif']:.1%} | {c['avg_utilisation']:.0%} |")
    add("")

    add("## 6. Supply chain risk register")
    add("")
    add("| Component | Sources | Max lead time | Risk | Drivers |")
    add("| --- | ---: | ---: | :---: | --- |")
    for r in bundle["risk"][:8]:
        add(f"| {r['component']} | {r['qualified_sources']} | {r['max_lead_time_days']}d | "
            f"{r['risk_band']} | {'; '.join(r['drivers'])} |")
    add("")

    add("## 7. Actions")
    add("")
    add("| ID | Severity | Area | Subject | Action |")
    add("| --- | :---: | --- | --- | --- |")
    for a in bundle["actions"]:
        add(f"| {a['id']} | {a['severity']} | {a['type']} | {a['subject']} | {a['action']} |")
    add("")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# HTML dashboard
# --------------------------------------------------------------------------

CSS = """
:root{
  --paper:#d7dee1; --surface:#eef2f3; --surface-2:#e3e9eb;
  --ink:#0f232d; --ink-soft:#415966; --rule:#9fb0b7;
  --oxide:#b3541e; --go:#1f6f5c; --warn:#bd8412; --alert:#9e2b25;
  --grid:rgba(15,35,45,.08);
}
*{box-sizing:border-box}
body{
  margin:0; padding:32px 20px 64px; background:var(--paper); color:var(--ink);
  font-family:"IBM Plex Sans",-apple-system,Segoe UI,sans-serif;
  background-image:linear-gradient(var(--grid) 1px,transparent 1px),
                   linear-gradient(90deg,var(--grid) 1px,transparent 1px);
  background-size:44px 44px;
}
.sheet{max-width:1180px;margin:0 auto}
h1,h2,h3,.stamp,.gate-name{font-family:"Barlow Condensed","IBM Plex Sans",sans-serif;
  text-transform:uppercase;letter-spacing:.04em;font-weight:600}
h1{font-size:clamp(30px,6vw,54px);line-height:.98;margin:0 0 4px}
h2{font-size:22px;margin:0 0 12px;padding-bottom:6px;border-bottom:2px solid var(--ink)}
.mono,td.num,.kpi-val,.tag{font-family:"IBM Plex Mono",ui-monospace,monospace}

.traveler{border:2px solid var(--ink);background:var(--surface);padding:20px 22px;margin-bottom:26px}
.traveler .meta{display:flex;flex-wrap:wrap;gap:0 28px;margin-top:12px;
  font-family:"IBM Plex Mono",monospace;font-size:12px;color:var(--ink-soft)}
.traveler .meta b{color:var(--ink);font-weight:600}

section{margin:34px 0}
.eyebrow{font-family:"IBM Plex Mono",monospace;font-size:11px;letter-spacing:.18em;
  text-transform:uppercase;color:var(--ink-soft);margin-bottom:6px}
p.note{max-width:74ch;font-size:14px;line-height:1.55;color:var(--ink-soft);margin:0 0 16px}

.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(168px,1fr));gap:2px;
  background:var(--ink);border:2px solid var(--ink)}
.kpi{background:var(--surface);padding:14px 16px}
.kpi-label{font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--ink-soft)}
.kpi-val{font-size:29px;font-weight:600;line-height:1.15;margin-top:4px}
.kpi-sub{font-size:11px;color:var(--ink-soft);font-family:"IBM Plex Mono",monospace}
.kpi.miss{background:#f5e2df}.kpi.pass{background:#e2eee8}

table{width:100%;border-collapse:collapse;font-size:13px;background:var(--surface)}
th{font-family:"Barlow Condensed",sans-serif;text-transform:uppercase;letter-spacing:.05em;
  font-size:13px;text-align:left;padding:7px 10px;border-bottom:2px solid var(--ink);white-space:nowrap}
td{padding:7px 10px;border-bottom:1px solid var(--rule);vertical-align:top}
td.num,th.num{text-align:right;font-size:12.5px}
tbody tr:nth-child(even) td{background:var(--surface-2)}

.grid-wrap{overflow-x:auto;border:2px solid var(--ink);background:var(--surface)}
.cov{border-collapse:collapse;min-width:760px}
.cov th{font-size:12px;padding:6px 8px}
.cov td{padding:0;border-bottom:1px solid var(--rule)}
.cov td.lbl{padding:6px 10px;font-family:"IBM Plex Mono",monospace;font-size:12px;white-space:nowrap}
.cell{position:relative;height:46px;width:100%;background:#fff;border-left:1px solid var(--rule)}
.fill{position:absolute;bottom:0;left:0;right:0}
.fill.ok{background:#cfe3db}.fill.mat{background:#e8cdbd}.fill.cap{background:#e6dcc0}
.cell .pct{position:absolute;top:4px;left:6px;font-family:"IBM Plex Mono",monospace;
  font-size:10.5px;color:var(--ink)}
.cell .cut{position:absolute;bottom:3px;left:6px;font-family:"IBM Plex Mono",monospace;
  font-size:9.5px;letter-spacing:.02em;color:var(--oxide)}
.cell.short::after{content:"";position:absolute;left:0;right:0;top:0;height:3px;background:var(--oxide)}
.legend{display:flex;gap:18px;flex-wrap:wrap;margin-top:10px;font-size:12px;color:var(--ink-soft)}
.swatch{display:inline-block;width:12px;height:12px;margin-right:6px;border:1px solid var(--rule)}

.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:16px}
.card{border:2px solid var(--ink);background:var(--surface);padding:16px 18px}
.card header{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
.grade{font-family:"Barlow Condensed",sans-serif;font-size:40px;line-height:.8;font-weight:700;
  border:2px solid var(--ink);padding:6px 12px}
.grade.A{background:var(--go);color:#fff;border-color:var(--go)}
.grade.B{background:var(--surface-2)}
.grade.C{background:#f2e3c4;border-color:var(--warn)}
.grade.D{background:var(--alert);color:#fff;border-color:var(--alert)}
.bar{height:7px;background:var(--surface-2);border:1px solid var(--rule);margin-top:3px}
.bar span{display:block;height:100%;background:var(--ink)}
.sub{font-size:11.5px;font-family:"IBM Plex Mono",monospace;color:var(--ink-soft);margin-top:9px}
.flags{margin:12px 0 0;padding-left:16px;font-size:12.5px;line-height:1.5}
.flags li{margin-bottom:3px}

.gates{display:flex;flex-wrap:wrap;gap:0;border:2px solid var(--ink);background:var(--surface)}
.gate{flex:1 1 150px;padding:12px 14px;border-right:1px solid var(--rule)}
.gate:last-child{border-right:none}
.gate-seq{font-family:"IBM Plex Mono",monospace;font-size:11px;color:var(--ink-soft)}
.gate-name{font-size:19px;margin:2px 0 6px}
.gate.done{background:#e2eee8}.gate.wip{background:#f7efd9}.gate.todo{background:var(--surface-2)}
.gate dl{margin:0;font-family:"IBM Plex Mono",monospace;font-size:11.5px;line-height:1.6;color:var(--ink-soft)}
.gate dl b{color:var(--ink)}

.tag{display:inline-block;padding:1px 7px;border:1px solid currentColor;font-size:11px;
  text-transform:uppercase;letter-spacing:.06em}
.tag.HIGH,.tag.RED,.tag.MISS,.tag.D{color:var(--alert)}
.tag.MEDIUM,.tag.AMBER{color:var(--warn)}
.tag.LOW,.tag.GREEN,.tag.PASS{color:var(--go)}
footer{margin-top:44px;padding-top:14px;border-top:1px solid var(--rule);
  font-family:"IBM Plex Mono",monospace;font-size:11.5px;color:var(--ink-soft)}
@media (max-width:640px){body{padding:18px 12px 48px}.traveler{padding:14px}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
"""


def _esc(v) -> str:
    return html.escape(str(v))


def _kpi(label: str, value: str, sub: str, ok: bool | None) -> str:
    cls = "" if ok is None else ("pass" if ok else "miss")
    return (f'<div class="kpi {cls}"><div class="kpi-label">{_esc(label)}</div>'
            f'<div class="kpi-val">{_esc(value)}</div>'
            f'<div class="kpi-sub">{_esc(sub)}</div></div>')


def _coverage_grid(ctx: OpsContext, result: dict) -> str:
    weeks = ctx.weeks
    by_sku: dict[str, dict[str, dict]] = {}
    for r in result["sku_plan"]:
        by_sku.setdefault(r["sku"], {})[r["week"]] = r

    head = "".join(f'<th class="num">{_esc(w.split("-")[1])}</th>' for w in weeks)
    body = []
    for sku in sorted(by_sku):
        cells = []
        for w in weeks:
            r = by_sku[sku].get(w)
            if not r:
                cells.append('<td><div class="cell"></div></td>')
                continue
            cov = min(1.0, r["demand_coverage"])
            cls = _cclass(r["binding_constraint"])
            cut = ""
            if r["binding_constraint"].startswith("material:"):
                cut = r["binding_constraint"].split(":", 1)[1]
            elif r["binding_constraint"] == "capacity":
                cut = "capacity"
            short = " short" if cov < 0.999 else ""
            cells.append(
                f'<td><div class="cell{short}">'
                f'<div class="fill {cls}" style="height:{cov*100:.0f}%"></div>'
                f'<span class="pct">{cov*100:.0f}%</span>'
                f'{f'<span class="cut">{_esc(cut)}</span>' if cut else ""}</div></td>')
        program = ctx.sku_index[sku]["program"]
        body.append(f'<tr><td class="lbl">{_esc(sku)}<br><span style="color:var(--ink-soft)">'
                    f'{_esc(program)}</span></td>{"".join(cells)}</tr>')
    return (f'<div class="grid-wrap"><table class="cov"><thead><tr><th>SKU</th>{head}</tr>'
            f'</thead><tbody>{"".join(body)}</tbody></table></div>')


def render_html(ctx: OpsContext, bundle: dict) -> str:
    s, dl = bundle["summary"], bundle["delivery_summary"]
    weeks = ctx.weeks

    kpis = "".join([
        _kpi("Demand coverage", f"{s['demand_coverage']:.1%}",
             f"target {TARGETS['demand_coverage']:.0%}",
             s["demand_coverage"] >= TARGETS["demand_coverage"]),
        _kpi("Commit coverage", f"{s['commit_coverage']:.1%}",
             f"target {TARGETS['commit_coverage']:.0%}",
             s["commit_coverage"] >= TARGETS["commit_coverage"]),
        _kpi("On time in full", f"{dl['otif']:.1%}", f"target {TARGETS['otif']:.0%}",
             dl["otif"] >= TARGETS["otif"]),
        _kpi("Fill rate", f"{dl['fill_rate']:.1%}", f"target {TARGETS['fill_rate']:.0%}",
             dl["fill_rate"] >= TARGETS["fill_rate"]),
        _kpi("Network FPY", f"{bundle['network_fpy']:.1%}", f"target {TARGETS['fpy']:.0%}",
             bundle["network_fpy"] >= TARGETS["fpy"]),
        _kpi("Backlog out", f"{s['closing_backlog_units']:,}",
             f"${s['revenue_at_risk_usd']:,.0f} at std cost", None),
    ])

    # constraint mix
    cmix = "".join(
        f"<tr><td class='mono'>{_esc(c['constraint'])}</td>"
        f"<td class='num'>{c['sku_weeks']}</td>"
        f"<td class='num'>{c['units_short']:,}</td></tr>"
        for c in bundle["constraint_mix"])

    # capacity
    cap_rows = "".join(
        f"<tr><td>{_esc(b['partner_name'])}</td><td>{_esc(b['site'])}</td>"
        f"<td class='num'>{b['avg_utilisation']:.0%}</td>"
        f"<td class='num'>{b['peak_utilisation']:.0%}</td>"
        f"<td class='mono'>{_esc(b['peak_week'])}</td>"
        f"<td class='num'>{b['total_units']:,}</td></tr>"
        for b in bundle["bottlenecks"])

    # gates
    gate_blocks = []
    for r in bundle["readiness"]:
        seq = [g for g in bundle["gates"] if g["program"] == r["program"]]
        cells = []
        for i, g in enumerate(seq, 1):
            cls = {"COMPLETE": "done", "IN PROGRESS": "wip"}.get(g["state"], "todo")
            cells.append(
                f'<div class="gate {cls}"><div class="gate-seq">{i:02d} / {len(seq):02d}</div>'
                f'<div class="gate-name">{_esc(g["phase"])}</div><dl>'
                f'<div>state <b>{_esc(g["state"].title())}</b></div>'
                f'<div>exit criteria <b>{g["exit_criteria_closed"]}/{g["exit_criteria_total"]}</b></div>'
                f'<div>build <b>{g["build_attainment"]:.0%}</b> of {g["planned_qty"]:,}</div>'
                f'<div>slip <b>{g["end_slip_days"]}d</b></div></dl></div>')
        risks = "".join(f"<li>{_esc(x)}</li>" for x in r["risks"]) or "<li>none open</li>"
        gate_blocks.append(
            f'<div style="margin-bottom:22px"><div class="eyebrow">{_esc(r["program"])} '
            f'&mdash; readiness {r["readiness_index"]:.2f} '
            f'<span class="tag {r["status"]}">{r["status"]}</span> &mdash; '
            f'launch {_esc(r["planned_launch"])} &rarr; exposed {_esc(r["exposed_launch"])}'
            f'</div><div class="gates">{"".join(cells)}</div>'
            f'<ul class="flags">{risks}</ul></div>')

    # partner cards
    cards = []
    for c in bundle["scorecards"]:
        bars = "".join(
            f'<div style="margin-top:7px"><div class="kpi-label">{_esc(k)} '
            f'<span class="mono">{v:.2f}</span></div>'
            f'<div class="bar"><span style="width:{v*100:.0f}%"></span></div></div>'
            for k, v in c["sub_scores"].items())
        flags = "".join(f"<li>{_esc(f)}</li>" for f in c["flags"]) or "<li>no open flags</li>"
        cards.append(
            f'<div class="card"><header><div><h3 style="margin:0;font-size:19px">'
            f'{_esc(c["partner_name"])}</h3>'
            f'<div class="sub">{_esc(c["site"])}, {_esc(c["region"])} &middot; '
            f'{c["lines"]} lines &middot; {c["skus_qualified"]} SKUs qualified</div></div>'
            f'<div class="grade {c["grade"]}">{c["grade"]}</div></header>'
            f'<div class="sub">FPY {c["fpy"]:.1%} &middot; {c["dppm"]:,} DPPM &middot; '
            f'OTIF {c["otif"]:.1%} &middot; load {c["avg_utilisation"]:.0%} &middot; '
            f'{c["planned_units"]:,} units planned</div>'
            f'{bars}<ul class="flags">{flags}</ul></div>')

    risk_rows = "".join(
        f"<tr><td class='mono'>{_esc(r['component'])}</td>"
        f"<td class='num'>{r['qualified_sources']}</td>"
        f"<td class='num'>{r['max_lead_time_days']}d</td>"
        f"<td class='num'>{r['coverage_ratio']:.2f}</td>"
        f"<td><span class='tag {r['risk_band']}'>{r['risk_band']}</span></td>"
        f"<td>{_esc('; '.join(r['drivers']))}</td></tr>"
        for r in bundle["risk"][:8])

    action_rows = "".join(
        f"<tr><td class='mono'>{_esc(a['id'])}</td>"
        f"<td><span class='tag {a['severity']}'>{a['severity']}</span></td>"
        f"<td>{_esc(a['type'])}</td><td>{_esc(a['subject'])}</td>"
        f"<td>{_esc(a['action'])}<div class='sub'>{_esc(a['detail'])}</div></td></tr>"
        for a in bundle["actions"])

    avail_rows = "".join(
        f"<tr><td class='mono'>{_esc(a['sku'])}</td><td>{_esc(a['lifecycle_phase'])}</td>"
        f"<td class='num'>{a['promised']:,}</td><td class='num'>{a['shipped']:,}</td>"
        f"<td class='num'>{a['fill_rate']:.1%}</td><td class='num'>{a['otif']:.0%}</td>"
        f"<td class='num'>{a['avg_slip_days']:.1f}d</td>"
        f"<td><span class='tag {'PASS' if a['status']=='PASS' else 'HIGH'}'>{a['status']}</span></td></tr>"
        for a in bundle["availability"])

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>FactoryPulse - Weekly Operations Review</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700&family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<style>{CSS}</style></head>
<body><div class="sheet">

<div class="traveler">
  <div class="eyebrow">Manufacturing operations control tower</div>
  <h1>Weekly operations review</h1>
  <div class="meta">
    <span>horizon <b>{_esc(weeks[0])} &rarr; {_esc(weeks[-1])}</b></span>
    <span>skus <b>{s['skus']}</b></span>
    <span>programs <b>{len(bundle['programs'])}</b></span>
    <span>partners <b>{len(ctx.partners)}</b></span>
    <span>planned build <b>{s['planned_units']:,}</b></span>
    <span>issued <b>{date.today().isoformat()}</b></span>
  </div>
</div>

<section>
  <div class="kpis">{kpis}</div>
</section>

<section>
  <div class="eyebrow">Signature view</div>
  <h2>Demand coverage, stamped with the binding constraint</h2>
  <p class="note">Each cell is one SKU in one week. Fill height is the share of demand the
  committed plan covers; the stamp underneath names what stopped the rest. A plan without
  this field is a number nobody can act on.</p>
  {_coverage_grid(ctx, bundle['result'])}
  <div class="legend">
    <span><i class="swatch" style="background:#cfe3db"></i>demand met</span>
    <span><i class="swatch" style="background:#e8cdbd"></i>cut by material</span>
    <span><i class="swatch" style="background:#e6dcc0"></i>cut by capacity</span>
    <span><i class="swatch" style="background:var(--oxide);height:3px;margin-bottom:3px"></i>shortfall week</span>
  </div>
</section>

<section>
  <div class="eyebrow">Input plan</div>
  <h2>What is holding the plan back</h2>
  <table><thead><tr><th>Binding constraint</th><th class="num">SKU-weeks</th>
  <th class="num">Units short</th></tr></thead><tbody>{cmix}</tbody></table>
</section>

<section>
  <div class="eyebrow">Production capacity</div>
  <h2>Line loading across the network</h2>
  <table><thead><tr><th>Partner</th><th>Site</th><th class="num">Avg load</th>
  <th class="num">Peak</th><th>Peak week</th><th class="num">Planned units</th></tr></thead>
  <tbody>{cap_rows}</tbody></table>
</section>

<section>
  <div class="eyebrow">New product launches</div>
  <h2>Production readiness by gate</h2>
  <p class="note">EVT, DVT, PVT and MP run in sequence, so the numbering is the schedule.
  A gate is only closed when its exit criteria are closed, not when its dates pass.</p>
  {"".join(gate_blocks)}
</section>

<section>
  <div class="eyebrow">Manufacturing partners</div>
  <h2>OEM scorecards</h2>
  <div class="cards">{"".join(cards)}</div>
</section>

<section>
  <div class="eyebrow">Availability and delivery timelines</div>
  <h2>Did it arrive on time, and was there enough of it</h2>
  <table><thead><tr><th>SKU</th><th>Phase</th><th class="num">Promised</th>
  <th class="num">Shipped</th><th class="num">Fill</th><th class="num">OTIF</th>
  <th class="num">Avg slip</th><th>Status</th></tr></thead><tbody>{avail_rows}</tbody></table>
</section>

<section>
  <div class="eyebrow">Supply chain design</div>
  <h2>Structural risk register</h2>
  <table><thead><tr><th>Component</th><th class="num">Sources</th><th class="num">Lead time</th>
  <th class="num">Coverage</th><th>Risk</th><th>Drivers</th></tr></thead>
  <tbody>{risk_rows}</tbody></table>
</section>

<section>
  <div class="eyebrow">Decisions</div>
  <h2>Action register</h2>
  <table><thead><tr><th>ID</th><th>Severity</th><th>Area</th><th>Subject</th>
  <th>Action</th></tr></thead><tbody>{action_rows}</tbody></table>
</section>

<footer>FactoryPulse &middot; generated from {len(ctx.demand):,} demand lines,
{len(ctx.supply):,} supply commitments, {len(ctx.quality):,} quality records and
{len(ctx.shipments):,} shipment lines &middot; no data leaves this machine.</footer>
</div></body></html>"""


# --------------------------------------------------------------------------
# orchestration
# --------------------------------------------------------------------------

def build_bundle(ctx: OpsContext) -> dict:
    result = planning.run_plan(ctx)
    util = capacity.utilisation(result["plan"], ctx)
    cards = oem.scorecards(ctx, result)
    readiness_rows = npi.readiness(ctx, result)
    risk_rows = supply_chain.component_risk(ctx, result)
    regions = supply_chain.regional_concentration(ctx)
    fpy_total = quality.fpy_by_partner(ctx)
    tested = sum(v["units_tested"] for v in fpy_total.values()) or 1
    network_fpy = sum(v["fpy"] * v["units_tested"] for v in fpy_total.values()) / tested

    return {
        "result": result,
        "summary": planning.plan_summary(result),
        "programs": planning.program_view(result),
        "weekly": planning.weekly_view(result),
        "constraint_mix": planning.constraint_mix(result),
        "utilisation": util,
        "bottlenecks": capacity.bottleneck_summary(util),
        "dedicated_capacity": capacity.dedicated_capacity(ctx),
        "scorecards": cards,
        "gates": npi.build_phase_status(ctx),
        "readiness": readiness_rows,
        "risk": risk_rows,
        "regions": regions,
        "assembly": supply_chain.assembly_footprint(ctx, result),
        "quality_detail": quality.fpy_by_partner_sku(ctx),
        "defects": quality.defect_pareto(ctx),
        "capa": quality.capa_status(ctx),
        "availability": delivery.availability_by_sku(ctx),
        "otif_partner": delivery.otif_by_partner(ctx),
        "delivery_summary": delivery.delivery_summary(ctx),
        "network_fpy": round(network_fpy, 4),
        "actions": action_register(ctx, result, cards, readiness_rows, risk_rows, regions),
    }


def write_all(ctx: OpsContext, bundle: dict, out_dir: str = OUTPUT_DIR) -> list[str]:
    ensure_output_dir(out_dir)
    written = []

    def p(name: str) -> str:
        return os.path.join(out_dir, name)

    html_path = p("ops_dashboard.html")
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(render_html(ctx, bundle))
    written.append(html_path)

    md_path = p("weekly_operations_review.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(render_markdown(ctx, bundle))
    written.append(md_path)

    exports = {
        "production_plan.csv": bundle["result"]["plan"],
        "sku_plan.csv": bundle["result"]["sku_plan"],
        "line_utilisation.csv": bundle["utilisation"],
        "partner_scorecard.csv": [
            {k: v for k, v in c.items() if k not in ("sub_scores", "flags")}
            | {"flags": " | ".join(c["flags"])} for c in bundle["scorecards"]],
        "npi_gate_status.csv": bundle["gates"],
        "launch_readiness.csv": [
            {k: v for k, v in r.items() if k not in ("components", "risks")}
            | {"risks": " | ".join(r["risks"])} for r in bundle["readiness"]],
        "supply_risk_register.csv": [
            {k: v for k, v in r.items() if k != "drivers"}
            | {"drivers": " | ".join(r["drivers"])} for r in bundle["risk"]],
        "quality_by_partner_sku.csv": bundle["quality_detail"],
        "capa_log.csv": bundle["capa"],
        "availability_by_sku.csv": bundle["availability"],
        "action_register.csv": bundle["actions"],
    }
    for name, rows in exports.items():
        if rows:
            written.append(write_csv(rows, p(name)))
    return written
