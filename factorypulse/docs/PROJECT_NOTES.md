# Project Notes

## Data provenance

All data bundled with FactoryPulse is synthetic and generated locally by
`tools/generate_dataset.py`. The dataset models three programs, six SKUs, three
manufacturing partners and an eight-week planning horizon. It does not represent a real
company, supplier, customer or confidential dataset.

## Why the model is deliberately explainable

The planner is designed around an operational review use case. Every shortfall carries a
binding constraint, every recommendation carries evidence, and business thresholds live
in `factorypulse/config.py`. This makes the output auditable and easier to challenge in a
cross-functional review.

## Known limitation

Line loading is a greedy heuristic: SKUs are considered in priority order and remaining
volume is assigned to the best qualified available line. It is fast and explainable, but
it is not a globally optimal mixed-integer or linear-programming solution. A production
version could run an LP/MILP benchmark alongside the heuristic and quantify the optimality
gap before changing the planning rule.

## What would change with production data

- Pull cycle time, OEE and yield from manufacturing execution systems rather than static
  tables.
- Track supplier confirmation status separately from committed quantity.
- Run the plan as a rolling forecast with weekly re-cuts.
- Measure plan stability and churn as the production week approaches.
- Add real supplier, tooling, logistics and qualification constraints to the feasibility
  model.
