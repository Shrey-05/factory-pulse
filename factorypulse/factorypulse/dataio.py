"""Loading layer: CSV in, typed dictionaries out.

Zero third-party dependencies on purpose. This runs on a locked-down factory
workstation with nothing but a system Python.
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
OUTPUT_DIR = os.path.join(ROOT, "output")

INT_FIELDS = {
    "demand_units", "channel_commit_units", "priority_tier", "qty_per", "lines",
    "shifts_per_day", "hours_per_shift", "days_per_week", "committed_units",
    "lead_time_days", "qualified_sources", "tooling_sets", "planned_qty",
    "actual_qty", "exit_criteria_total", "exit_criteria_closed", "units_tested",
    "units_failed", "promised_units", "shipped_units",
}
FLOAT_FIELDS = {
    "oee", "labor_flex_pct", "cycle_time_sec", "line_yield", "target_fpy",
    "std_cost_usd",
}


def _cast(key: str, value: str) -> Any:
    if value == "":
        return None if key in INT_FIELDS | FLOAT_FIELDS else ""
    if key in INT_FIELDS:
        return int(float(value))
    if key in FLOAT_FIELDS:
        return float(value)
    return value


def load_table(name: str, data_dir: str = DATA_DIR) -> list[dict[str, Any]]:
    path = os.path.join(data_dir, name)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"Missing {name}. Run: python3 tools/generate_dataset.py"
        )
    with open(path, newline="", encoding="utf-8") as fh:
        return [{k: _cast(k, v) for k, v in row.items()}
                for row in csv.DictReader(fh)]


@dataclass
class OpsContext:
    """Every table the planning engine needs, loaded once."""

    skus: list[dict] = field(default_factory=list)
    demand: list[dict] = field(default_factory=list)
    bom: list[dict] = field(default_factory=list)
    supply: list[dict] = field(default_factory=list)
    partners: list[dict] = field(default_factory=list)
    qualification: list[dict] = field(default_factory=list)
    builds: list[dict] = field(default_factory=list)
    quality: list[dict] = field(default_factory=list)
    shipments: list[dict] = field(default_factory=list)

    # ---- lookups ---------------------------------------------------------
    @property
    def sku_index(self) -> dict[str, dict]:
        return {s["sku"]: s for s in self.skus}

    @property
    def partner_index(self) -> dict[str, dict]:
        return {p["partner_id"]: p for p in self.partners}

    @property
    def weeks(self) -> list[str]:
        return sorted({d["week"] for d in self.demand})

    def bom_for(self, sku: str) -> list[dict]:
        return [b for b in self.bom if b["sku"] == sku]

    def qualified_partners(self, sku: str) -> list[dict]:
        return [q for q in self.qualification if q["sku"] == sku]

    def qualified_skus(self, partner_id: str) -> list[str]:
        return [q["sku"] for q in self.qualification if q["partner_id"] == partner_id]


def load_context(data_dir: str = DATA_DIR) -> OpsContext:
    return OpsContext(
        skus=load_table("skus.csv", data_dir),
        demand=load_table("demand_plan.csv", data_dir),
        bom=load_table("bom.csv", data_dir),
        supply=load_table("component_supply.csv", data_dir),
        partners=load_table("oem_partners.csv", data_dir),
        qualification=load_table("line_qualification.csv", data_dir),
        builds=load_table("build_events.csv", data_dir),
        quality=load_table("quality_records.csv", data_dir),
        shipments=load_table("shipments.csv", data_dir),
    )


def ensure_output_dir(path: str = OUTPUT_DIR) -> str:
    os.makedirs(path, exist_ok=True)
    return path
