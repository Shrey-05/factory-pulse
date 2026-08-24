# Methodology

Every number the pipeline produces, and how it is produced. All weights and thresholds
live in `factorypulse/config.py`.

---

## 1. Production capacity

Capacity is modelled as a shared pool of effective line-seconds per manufacturing partner
per week. Units only appear once the product mix is known, because a line trades SKUs
against each other.

```
effective_line_seconds = lines × shifts_per_day × hours_per_shift × days_per_week × 3600 × OEE
surge_line_seconds     = effective_line_seconds × labor_flex_pct
units_per_second(sku)  = line_yield ÷ cycle_time_sec
dedicated_units(sku)   = effective_line_seconds × units_per_second(sku)
utilisation            = line_seconds_used ÷ effective_line_seconds
```

Yield sits inside the capacity model rather than beside it. A line running at 90% FPY has
lost 10% of its capacity, and calling that a quality problem rather than a capacity problem
does not get the units back.

---

## 2. Input plan prioritisation

Each SKU is scored 0–1 each week. Weights: tier 0.34, lifecycle 0.26, commitment coverage
0.22, contribution 0.10, backlog 0.08.

| Component | Definition |
| --- | --- |
| `tier` | Tier 1 (launch or contractual commit) = 1.00, tier 2 = 0.65, tier 3 = 0.35 |
| `lifecycle` | NPI 1.00, Ramp 0.80, Mature 0.50, EOL 0.20 |
| `commit_coverage` | channel commitment ÷ total demand, capped at 1.0 |
| `margin` | standard cost ÷ highest standard cost in the portfolio (contribution proxy) |
| `backlog` | prior unserved demand ÷ demand, capped at 1.0 |

Allocation walks the ranked list. For each SKU:

```
gross_need     = demand + opening_backlog
feasible       = min over BOM lines of ⌊available[component] ÷ qty_per⌋
binding        = the component that produced that minimum
```

The draw is only committed for units that actually get placed on a line, so material is
never consumed for a build that capacity cannot run. Unconsumed supply carries forward as
inventory; unserved need carries forward as backlog, which raises the SKU's score the
following week. A SKU starved twice climbs the ranking on its own.

---

## 3. Line loading

For each SKU, in priority order:

1. **Dual-source floors first.** `SOURCING_POLICY` sets the minimum share of a SKU's build
   that must be placed at a designated secondary partner. Pure cost logic sends everything
   to the fastest line; the floor keeps the second source qualified and the tooling warm.
2. **Then efficiency.** Remaining volume goes to qualified partners ranked by
   `line_yield ÷ cycle_time`, until the SKU is covered or line-seconds run out.

Each placement records the seconds consumed and the allocation reason.

### Binding constraint

```
capacity_gap = feasible − placed
material_gap = gross_need − feasible

if material_gap > 0 and material_gap ≥ capacity_gap  →  "material:<component>"
elif capacity_gap > 0                                →  "capacity"
else                                                 →  "demand"
```

Every SKU-week carries exactly one binding constraint, and any shortfall carries a
constraint other than `demand`. That invariant is enforced by test.

---

## 4. Quality

```
FPY   = (units_tested − units_failed) ÷ units_tested
DPPM  = (units_failed ÷ units_tested) × 1,000,000
```

Defect Pareto ranks failure modes by failed units with a running cumulative share. CAPA
age is measured from open date to close date, or to the status date if still open, against
a 30-day closure target. CAPA responsiveness — the share of a partner's corrective actions
closed inside the window — feeds the partner scorecard.

---

## 5. Availability and delivery timelines

Scored separately before being combined, because they fail for different reasons:

```
on_time = actual_ship_date ≤ promised_ship_date
in_full = shipped_units ÷ promised_units ≥ 0.98
OTIF    = on_time AND in_full
fill_rate = Σ shipped ÷ Σ promised
slip_days = actual_ship_date − promised_ship_date
```

Fill rate is the closest available proxy for shelf availability; OTIF is the promise-keeping
measure. A site can hold 99% fill rate and still miss OTIF badly by shipping late.

---

## 6. OEM partner scorecard

Weights: quality 0.35, delivery 0.30, capacity 0.20, responsiveness 0.15.

| Sub-score | Definition |
| --- | --- |
| quality | FPY ÷ 95% target, capped at 1.0 |
| delivery | OTIF ÷ 95% target, capped at 1.0 |
| capacity | posture curve, below |
| responsiveness | share of CAPAs closed within 30 days |

**Capacity posture** rewards a site that is well loaded but still able to recover:

```
utilisation > 92%   →  1 − (utilisation − 0.92) × 4     (no recovery headroom)
utilisation < 60%   →  0.55 + (utilisation ÷ 0.60) × 0.25  (qualification decaying)
otherwise           →  1.0
```

Grades: A ≥ 0.90, B ≥ 0.80, C ≥ 0.70, D below.

---

## 7. Production readiness (NPI)

Gate sequence EVT → DVT → PVT → MP. Weights: exit criteria 0.30, build attainment 0.25,
schedule 0.20, yield 0.15, capacity secured 0.10.

| Component | Definition |
| --- | --- |
| exit_criteria | mean of `closed ÷ total` across the program's gates |
| build_attainment | mean of `actual_qty ÷ planned_qty` across started gates |
| schedule | `1 − worst_end_slip_days ÷ 30`, floored at 0 |
| yield | achieved FPY ÷ the gate's FPY requirement, capped at 1.0 |
| capacity_secured | network weekly ceiling ÷ peak weekly demand, capped at 1.0 |

Status bands: GREEN ≥ 0.85, AMBER ≥ 0.70, RED below.

**Exposed launch date** = planned launch + worst gate slip. This is the honest date — what
the factory is holding, rather than what the roadmap says. A gate is closed when its exit
criteria are closed, not when its dates pass.

---

## 8. Supply chain design risk

Risk score per component, additive and capped at 1.0:

| Driver | Weight |
| --- | --- |
| Single qualified source | +0.45 |
| Lead time > 60 days | +0.25 |
| Lead time > planning horizon (56 days) | +0.10 |
| All volume in one region | +0.12 |
| Supplier concentration HHI > 0.45 with multiple sources | +0.08 |
| Bound the plan at least once in the horizon | +0.15 |

Bands: HIGH ≥ 0.60, MEDIUM ≥ 0.35, LOW below.

Concentration uses the Herfindahl-Hirschman index, `Σ(share²)` across suppliers of a
component — 1.0 for a monopoly, 0.5 for an even two-way split. It is reported alongside the
source count because two suppliers at a 95/5 split is a single source wearing a disguise.

---

## 9. Action register

Actions are generated, not hand-written, from: coverage below target, program commitment
coverage below 100%, AMBER or RED launch readiness, single-source SKUs, overloaded and
under-loaded sites, FPY below target, HIGH component risk, regional concentration above
50%, and network OTIF below target. Each carries type, subject, evidence, recommended
action and severity, sorted with high severity first.
