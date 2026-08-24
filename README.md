[README.md](https://github.com/user-attachments/files/31391804/README.md)
# FactoryPulse

**A manufacturing operations planning and production readiness engine for consumer hardware.**

FactoryPulse takes demand, component supply commitments, contract manufacturing capacity,
build history, quality records and shipment history, and produces the two things a hardware
operations team actually needs every week:

1. **A committed production plan** — how many units of each SKU get built, at which
   manufacturing partner, in which week.
2. **The reason for every unit that is *not* in that plan** — material, capacity, or demand,
   named down to the specific component.

That second output is the point. A coverage number nobody can act on is a status update;
a coverage number with the binding constraint stamped on it is a decision.

```
demand + backlog
   → input plan prioritisation      (which SKU gets the constrained parts, and why)
   → material feasibility           (bill of materials against weekly supply commitments)
   → line loading                   (across qualified OEM partners, yield-adjusted)
   → committed build plan           (with the binding constraint recorded per SKU-week)
   → readiness, scorecards, risk    (launch gates, partner grades, structural exposure)
   → action register                (ranked, owned, specific)
```

---

## Run it

No dependencies. No install. Python 3.10+.

```bash
python3 tools/generate_dataset.py     # build the synthetic dataset (deterministic)
python3 run_pipeline.py               # plan, score, report
python3 -m unittest discover -s tests # 32 tests
```

Useful flags:

```bash
python3 run_pipeline.py --section plan --section npi   # one part of the review
python3 run_pipeline.py --quiet                        # write files, print nothing
```

Outputs land in `output/`:

| File | What it is |
| --- | --- |
| `ops_dashboard.html` | The weekly review dashboard — open it in a browser |
| `weekly_operations_review.md` | The same review as a markdown brief for the pack |
| `production_plan.csv` | Committed build by week × SKU × partner |
| `sku_plan.csv` | Demand, priority rank, gaps and binding constraint per SKU-week |
| `line_utilisation.csv` | Line-second loading per partner per week |
| `partner_scorecard.csv` | OEM grades with sub-scores and flags |
| `npi_gate_status.csv` / `launch_readiness.csv` | EVT→DVT→PVT→MP status and launch exposure |
| `supply_risk_register.csv` | Component risk with drivers |
| `quality_by_partner_sku.csv` / `capa_log.csv` | FPY, DPPM, corrective action aging |
| `availability_by_sku.csv` | Fill rate, OTIF and slip by SKU |
| `action_register.csv` | Everything above, converted into ranked actions |

---

## What the model does

### Factory operations planning
The weekly loop is the plan of record. Demand and prior-week backlog become gross need;
the input plan decides who gets scarce parts; line loading places feasible units on
qualified lines at qualified partners; unmet need becomes next week's backlog and carries
a named constraint. `factorypulse/planning.py`

### Input plan prioritisation
When a component is short, somebody decides which SKU gets it. FactoryPulse scores every
SKU on five weighted factors — commitment tier, lifecycle phase, hard channel commitment
coverage, contribution, and accumulated backlog — and allocates in rank order. The score
components stay attached to the output, so the call can be defended in a review rather
than relitigated. `factorypulse/input_plan.py`

### Production capacity
Capacity is held as a pool of **effective line-seconds** per partner per week, not a fixed
units-per-SKU number, because a real line trades one SKU against another:

```
effective_line_seconds = lines × shifts × hours × days × 3600 × OEE
units_per_second(sku)  = line_yield ÷ cycle_time_sec
```

Yield sits inside the capacity model on purpose — every point of first pass yield is
capacity that has already been paid for. `factorypulse/capacity.py`

### OEM operations and manufacturing partners
One composite grade per partner from four sub-scores — quality, delivery, capacity posture
and CAPA responsiveness — with the sub-scores kept visible. Capacity posture penalises both
ends: a site above 92% load has no recovery headroom, and a site below 60% is losing the
qualification it was expensive to earn. `factorypulse/oem.py`

### New product launches and production readiness
Gates run EVT → DVT → PVT → MP. A readiness index per program combines exit criteria
closure, build attainment, schedule slip, achieved yield against the gate requirement, and
whether mass production capacity is genuinely secured. Slip converts to an **exposed launch
date** — the date the factory is actually holding, as opposed to the one on the roadmap.
`factorypulse/npi.py`

### Supply chain design
Weekly firefighting hides structural problems, so these are scored separately: sourcing
depth, lead times that run past the planning horizon, and regional concentration measured
with a Herfindahl-Hirschman index. Output is a ranked risk register, because each line
needs an owner. `factorypulse/supply_chain.py`

### Quality
First pass yield and DPPM by partner and by SKU, a defect Pareto, and CAPA aging against a
30-day closure target. `factorypulse/quality.py`

### Availability and delivery timelines
On time and in full are scored separately before being combined, because they fail for
different reasons and get fixed by different people. `factorypulse/delivery.py`

---

## What the sample dataset shows

The bundled dataset models three programs across three manufacturing partners over an
8-week horizon — 144 demand lines, 136 supply commitments, 80 quality records, 80 shipment
lines. Running the pipeline surfaces:

- **92.9% demand coverage** against a 95% target, with 53,310 units of backlog leaving the
  horizon and $53.1M at standard cost behind it.
- **A single-source silicon constraint** (`SOC-A19`, one qualified supplier, 84-day lead
  time) binding the plan in 9 SKU-weeks and costing 90,158 units.
- **A bottleneck site at 95% average load**, peaking at 100% in W14 — no recovery headroom
  and no room for upside.
- **A second-source site at 29% load with 90.6% FPY**, which is the more interesting
  problem: the dual-source strategy is on paper but not in the numbers.
- **A flagship launch at AMBER**, PVT running at 39% of planned build quantity with 17 open
  exit criteria, putting 14 days of exposure on the launch date.
- **14 ranked actions**, 10 of them high severity, each carrying its evidence.

---

## Design decisions

**Zero dependencies.** The target user is a planner on a locked-down workstation. Standard
library only means it runs anywhere Python does.

**Deterministic data.** `tools/generate_dataset.py` is seeded, so every run produces
identical, reviewable numbers, and a change in output means a change in logic.

**Constraints are first-class.** Every shortfall carries the component or resource that
caused it. Aggregate numbers without attribution generate meetings, not decisions.

**Weights live in one file.** `factorypulse/config.py` holds every threshold, target and
weight. Business rules change often; the engine should not.

**Sub-scores stay visible.** "You are a D" is a useless conversation. "Your OTIF is 54%
against a 95% target and it is concentrated in three weeks" is not.

---

## Layout

```
factorypulse/
├── run_pipeline.py              CLI entry point
├── factorypulse/
│   ├── config.py                targets, weights, sourcing policy
│   ├── dataio.py                CSV loading, OpsContext
│   ├── capacity.py              line-seconds, OEE, bottlenecks
│   ├── input_plan.py            prioritisation and material allocation
│   ├── planning.py              the weekly planning loop
│   ├── quality.py               FPY, DPPM, Pareto, CAPA
│   ├── delivery.py              OTIF, fill rate, slip
│   ├── oem.py                   partner scorecards, sourcing actions
│   ├── npi.py                   build gates, readiness index
│   ├── supply_chain.py          sourcing depth, lead time, concentration
│   └── report.py                markdown, HTML dashboard, CSV extracts
├── data/                        9 input tables
├── output/                      generated artifacts
├── tools/generate_dataset.py    deterministic dataset builder
├── tests/                       32 unit tests
└── docs/METHODOLOGY.md          every formula and scoring rule
```

~2,800 lines of Python. MIT licensed, sample data is synthetic and models no real company.
