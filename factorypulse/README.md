# FactoryPulse

**Manufacturing operations planning, factory readiness, NPI and supply-chain risk — in one explainable weekly operating review.**

FactoryPulse is a dependency-free Python project that turns demand, component supply
commitments, manufacturing-partner capacity, quality records and shipment history into:

1. a **committed production plan** by week × SKU × manufacturing partner; and
2. an **exception and action register** explaining why every unmet unit is constrained.

The central design principle is simple: **a coverage percentage is a status update; a
coverage percentage with the binding constraint attached is a decision.**

> **Data note:** the bundled dataset is synthetic and deterministic. It models no real
> company or confidential information.

---

## Why this project exists

A weekly manufacturing review has to answer more than *"How much can we build?"* It also
has to answer:

- Which SKU gets scarce components when supply is short?
- Which manufacturing partner should carry the build?
- Is nominal capacity actually recoverable capacity?
- Is a second source genuinely usable or only qualified on paper?
- Which NPI gate is putting the launch at risk?
- What is the root cause of every shortfall?
- Which corrective action should be taken first?

FactoryPulse makes those decisions explicit and reproducible.

---

## Operating flow

```text
Demand + backlog
      │
      ▼
Input-plan prioritisation
      │
      ├── commitment tier
      ├── lifecycle phase
      ├── channel commitment coverage
      ├── contribution proxy
      └── rolling backlog
      │
      ▼
Material feasibility ──────► named component constraint
      │
      ▼
Yield/OEE-adjusted line loading
      │
      ▼
Committed production plan
      │
      ├── capacity / bottlenecks
      ├── quality / FPY / DPPM / CAPA
      ├── delivery / OTIF / fill rate
      ├── OEM partner scorecards
      ├── NPI readiness / launch exposure
      └── supply-chain structural risk
      │
      ▼
Ranked action register
```

---

## Sample scenario

The bundled scenario covers **3 programs, 6 SKUs, 3 manufacturing partners and 8 weeks**.
A reproducible pipeline run surfaces:

| Signal | Sample result |
| --- | ---: |
| Demand coverage | **92.9%** vs **95%** target |
| Horizon backlog | **53,310 units** |
| Single-source component constraint | **SOC-A19**, 84-day lead time |
| Units affected by the binding component | **90,158** across 9 SKU-weeks |
| Bottleneck site | **95% average load**, 100% peak |
| Second-source site | **29% load**, **90.6% FPY** |
| Flagship launch status | **AMBER** |
| Flagship PVT attainment | **39%** of planned build quantity |
| Open launch exit criteria | **17** |
| Launch exposure | **14 days** |
| Ranked corrective actions | **14**, including 10 high-severity actions |

These values are outputs of the bundled synthetic scenario, not claims about a real
manufacturer.

---

## Core capabilities

### 1. Factory operations planning

`factorypulse/planning.py` runs the weekly planning loop. Demand and prior-week backlog
become gross need; constrained inputs are allocated according to a weighted priority rule;
feasible units are placed on qualified manufacturing partners; unmet need rolls forward as
backlog with a named binding constraint.

### 2. Input-plan prioritisation

`factorypulse/input_plan.py` scores SKUs on five weighted factors:

- commitment tier
- lifecycle phase
- hard channel commitment coverage
- contribution proxy
- accumulated backlog

The score and its components remain visible in the output so an allocation decision can be
defended in a review.

### 3. Production capacity

`factorypulse/capacity.py` models capacity as effective **line-seconds**, rather than a
fixed units-per-SKU ceiling:

```text
effective_line_seconds = lines × shifts × hours × days × 3600 × OEE
units_per_second        = line_yield ÷ cycle_time_sec
utilisation             = line_seconds_used ÷ effective_line_seconds
```

Yield is embedded in the capacity model because poor FPY consumes real production capacity.

### 4. OEM / manufacturing-partner operations

`factorypulse/oem.py` produces partner scorecards from quality, delivery, capacity posture
and CAPA responsiveness. The model also enforces selected secondary-source floors so a
qualified backup remains operationally viable instead of becoming a paper qualification.

### 5. NPI and production readiness

`factorypulse/npi.py` evaluates **EVT → DVT → PVT → MP** gates using exit-criteria closure,
build attainment, schedule, yield and secured capacity. Gate slip is translated into an
**exposed launch date** rather than hiding the schedule impact behind the original roadmap
date.

### 6. Supply-chain design risk

`factorypulse/supply_chain.py` scores structural component risk using sourcing depth, lead
time and regional concentration, including Herfindahl-Hirschman Index (HHI).

### 7. Quality and delivery

`factorypulse/quality.py` calculates FPY, DPPM, defect Pareto and CAPA aging.
`factorypulse/delivery.py` separates on-time performance from in-full performance before
calculating OTIF and fill rate.

### 8. Explainable reporting

`factorypulse/report.py` converts one pipeline run into:

- an HTML weekly operations dashboard;
- a markdown operating-review brief; and
- CSV extracts for planning, readiness, partner, quality, delivery, risk and action review.

---

## Quick start

**Requirements:** Python 3.10+ and no third-party runtime packages.

```bash
# 1. Generate the deterministic synthetic scenario
python3 tools/generate_dataset.py

# 2. Run the complete operating review
python3 run_pipeline.py

# 3. Run the 32-test suite
python3 -m unittest discover -s tests -v
```

Useful options:

```bash
python3 run_pipeline.py --section plan --section npi
python3 run_pipeline.py --quiet
```

Or use the Makefile:

```bash
make all
make test
make clean
```

For a fuller walkthrough, see [`docs/GETTING_STARTED.md`](docs/GETTING_STARTED.md).

---

## Output map

| Output | Purpose |
| --- | --- |
| `ops_dashboard.html` | Executive/weekly operating review |
| `weekly_operations_review.md` | Written operating-review brief |
| `production_plan.csv` | Committed build by week × SKU × partner |
| `sku_plan.csv` | Demand, priority, gaps and binding constraint |
| `line_utilisation.csv` | Partner loading and bottleneck view |
| `partner_scorecard.csv` | Manufacturing-partner grades and flags |
| `npi_gate_status.csv` | EVT/DVT/PVT/MP gate status |
| `launch_readiness.csv` | Readiness index and exposed launch date |
| `supply_risk_register.csv` | Component risk and structural drivers |
| `quality_by_partner_sku.csv` | FPY / DPPM by partner and SKU |
| `capa_log.csv` | Corrective-action aging |
| `availability_by_sku.csv` | Fill rate, OTIF and slip |
| `action_register.csv` | Ranked, evidence-backed corrective actions |

---

## Methodology

The detailed formulas, weights and thresholds are documented in
[`docs/METHODOLOGY.md`](docs/METHODOLOGY.md).

Important design choices include:

- **Material conservation:** components are not consumed for units that cannot actually be
  placed on a line.
- **Backlog roll-forward:** unserved demand carries into the next week and influences the
  next prioritisation cycle.
- **Named constraints:** shortfalls are attributed to material or capacity rather than
  left as unexplained gaps.
- **Visible sub-scores:** partner and readiness scores expose the underlying drivers.
- **Centralised business rules:** weights and targets live in `factorypulse/config.py`.
- **Deterministic data:** changing code changes outputs; rerunning the same code reproduces
  the same scenario.

---

## Testing

The repository contains **32 unit tests** covering:

- OEE- and yield-adjusted capacity
- qualified-line constraints
- material feasibility and BOM conservation
- backlog roll-forward
- sourcing floors
- quality / FPY / DPPM
- OTIF and shipment timing
- partner scoring and corrective actions
- NPI readiness and launch-date exposure
- supply-chain risk and concentration
- report completeness and HTML rendering

GitHub Actions runs the deterministic data generation, pipeline and test suite across
Python 3.10–3.13.

---

## Known limitation

The line-loading heuristic is **greedy, not globally optimal**. It prioritises SKUs and then
uses the best qualified available line. This is intentionally fast and explainable, but a
linear or mixed-integer optimisation model could find a better global allocation in tight
weeks.

That trade-off is deliberate: the project optimises for **explainability and reviewability**
first. A production-grade evolution could run an LP/MILP benchmark alongside the heuristic
and quantify the optimality gap before changing the operating rule.

See [`docs/PROJECT_NOTES.md`](docs/PROJECT_NOTES.md) for data provenance and production-data
considerations.

---

## Repository layout

```text
factorypulse/
├── run_pipeline.py
├── factorypulse/
│   ├── config.py
│   ├── dataio.py
│   ├── capacity.py
│   ├── input_plan.py
│   ├── planning.py
│   ├── quality.py
│   ├── delivery.py
│   ├── oem.py
│   ├── npi.py
│   ├── supply_chain.py
│   └── report.py
├── data/
├── output/
├── tests/
├── tools/generate_dataset.py
├── docs/
└── .github/workflows/ci.yml
```

---

## Portfolio / resume material

The repository includes supporting interview and resume documentation under `docs/`,
including the project's keyword-to-evidence mapping and defensible resume bullets.

If this repository is being reviewed for an operations role, start with:

1. [`README.md`](README.md)
2. [`output/ops_dashboard.html`](output/ops_dashboard.html)
3. [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md)
4. [`factorypulse/planning.py`](factorypulse/planning.py)
5. [`factorypulse/capacity.py`](factorypulse/capacity.py)
6. [`factorypulse/npi.py`](factorypulse/npi.py)
7. [`tests/test_factorypulse.py`](tests/test_factorypulse.py)

---

## License

MIT. See [`LICENSE`](LICENSE).
