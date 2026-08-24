"""Central planning parameters.

Everything the business can argue about lives here, so the engine itself stays
free of magic numbers. Change a weight, re-run, and the plan moves.
"""

from __future__ import annotations

# --- Input plan prioritisation weights (must sum to 1.0) ------------------
PRIORITY_WEIGHTS = {
    "tier": 0.34,            # 1 = launch/contractual commit, 3 = replenishment
    "lifecycle": 0.26,       # NPI and Ramp outrank Mature and EOL
    "commit_coverage": 0.22, # how much of the ask is a hard channel commitment
    "margin": 0.10,          # standard cost as a proxy for contribution
    "backlog": 0.08,         # unserved demand carried from prior weeks
}

LIFECYCLE_SCORE = {"NPI": 1.00, "Ramp": 0.80, "Mature": 0.50, "EOL": 0.20}
TIER_SCORE = {1: 1.00, 2: 0.65, 3: 0.35}

# --- Operating targets ----------------------------------------------------
TARGETS = {
    "demand_coverage": 0.95,   # planned build ÷ demand
    "commit_coverage": 1.00,   # planned build ÷ hard channel commitments
    "otif": 0.95,              # on time in full
    "fill_rate": 0.97,         # availability against promise
    "fpy": 0.95,               # first pass yield
    "dppm": 20000,             # defective parts per million ceiling
    "utilisation_high": 0.92,  # above this a site has no recovery headroom
    "utilisation_low": 0.60,   # below this the line is being under-loaded
    "capa_close_days": 30,
}

# --- OEM partner scorecard weights (must sum to 1.0) ----------------------
SCORECARD_WEIGHTS = {
    "quality": 0.35,
    "delivery": 0.30,
    "capacity": 0.20,
    "responsiveness": 0.15,
}

GRADE_BANDS = [(0.90, "A"), (0.80, "B"), (0.70, "C"), (0.0, "D")]

# --- Production readiness gate weights (must sum to 1.0) ------------------
READINESS_WEIGHTS = {
    "exit_criteria": 0.30,
    "build_attainment": 0.25,
    "schedule": 0.20,
    "yield": 0.15,
    "capacity_secured": 0.10,
}

READINESS_BANDS = [(0.85, "GREEN"), (0.70, "AMBER"), (0.0, "RED")]

# --- Supply chain design risk --------------------------------------------
RISK = {
    "single_source_penalty": 0.45,
    "long_lead_days": 60,        # beyond the planning horizon = commit risk
    "concentration_hhi_warn": 0.45,
    "buffer_weeks_target": 2.0,
}

# --- Sourcing policy ------------------------------------------------------
# Minimum share of a SKU's weekly build that must be placed at a secondary
# manufacturing partner. Pure cost logic would put everything on the fastest
# line; these floors keep the second source qualified, the tooling warm and the
# network resilient to a single-site event.
SOURCING_POLICY = {
    "HA-128-SLV": {"OEM-102": 0.25},
    "HA-256-SLV": {"OEM-102": 0.20},
    "HP-256-BLK": {"OEM-102": 0.10},
}

PLANNING_HORIZON_WEEKS = 8
