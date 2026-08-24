# Getting Started

FactoryPulse is intentionally dependency-free at runtime. You only need Python 3.10+.

## 1. Generate the sample data

```bash
python3 tools/generate_dataset.py
```

The generator is deterministic, so the bundled scenario can be reproduced exactly.

## 2. Run the full pipeline

```bash
python3 run_pipeline.py
```

For a quiet run:

```bash
python3 run_pipeline.py --quiet
```

## 3. Run selected sections

```bash
python3 run_pipeline.py --section plan --section npi
```

## 4. Run the tests

```bash
python3 -m unittest discover -s tests -v
```

The repository currently contains 32 tests covering material conservation, capacity
ceilings, backlog roll-forward, sourcing floors, quality, delivery, partner scoring,
NPI readiness, supply-chain risk and report generation.

## 5. Inspect the outputs

Open `output/ops_dashboard.html` in a browser for the weekly operating review. The CSV
files in `output/` are machine-readable extracts of the same run.
