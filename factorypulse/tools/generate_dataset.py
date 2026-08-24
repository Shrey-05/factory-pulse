"""Generate the synthetic manufacturing operations dataset.

The dataset is deterministic (fixed seed) so every run of the planning engine
produces identical, reviewable numbers. It models a consumer-hardware company
running three programs across three contract manufacturing (OEM) partners.

Usage:  python3 tools/generate_dataset.py
"""

from __future__ import annotations

import csv
import os
import random
from datetime import date, timedelta

SEED = 1729
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

YEAR = 2026
WEEKS = list(range(10, 18))  # 8-week rolling operating horizon


def week_label(w: int) -> str:
    return f"{YEAR}-W{w:02d}"


def week_start(w: int) -> date:
    return date.fromisocalendar(YEAR, w, 1)


SKUS = [
    # sku, program, family, lifecycle_phase, launch_date, target_fpy, std_cost
    ("HP-256-BLK", "Halo Pro", "Halo", "NPI", "2026-05-04", 0.93, 412.00),
    ("HP-512-BLK", "Halo Pro", "Halo", "NPI", "2026-05-04", 0.93, 468.00),
    ("HA-128-SLV", "Halo Air", "Halo", "Ramp", "2026-03-16", 0.95, 268.00),
    ("HA-256-SLV", "Halo Air", "Halo", "Ramp", "2026-03-16", 0.95, 296.00),
    ("OB2-WHT", "Orbit Buds 2", "Orbit", "Mature", "2025-09-15", 0.97, 61.50),
    ("OB2-BLK", "Orbit Buds 2", "Orbit", "Mature", "2025-09-15", 0.97, 61.50),
]

# sku -> (base weekly demand, tier, growth per week)
DEMAND_SHAPE = {
    "HP-256-BLK": (9000, 1, 1400),
    "HP-512-BLK": (4200, 1, 700),
    "HA-128-SLV": (16000, 2, 400),
    "HA-256-SLV": (9500, 2, 250),
    "OB2-WHT": (26000, 3, -300),
    "OB2-BLK": (21000, 3, -250),
}

REGIONS = ["AMR", "EMEA", "APAC"]
REGION_SPLIT = {"AMR": 0.42, "EMEA": 0.31, "APAC": 0.27}

BOM = [
    # sku, component, commodity, qty_per, critical
    ("HP-256-BLK", "SOC-A19", "Silicon", 1, "Y"),
    ("HP-256-BLK", "DISP-6P1", "Display", 1, "Y"),
    ("HP-256-BLK", "DRAM-8G", "Memory", 1, "Y"),
    ("HP-256-BLK", "CAM-48M", "Camera", 2, "Y"),
    ("HP-256-BLK", "BATT-4400", "Battery", 1, "Y"),
    ("HP-256-BLK", "ENC-AL", "Enclosure", 1, "N"),
    ("HP-512-BLK", "SOC-A19", "Silicon", 1, "Y"),
    ("HP-512-BLK", "DISP-6P1", "Display", 1, "Y"),
    ("HP-512-BLK", "DRAM-8G", "Memory", 2, "Y"),
    ("HP-512-BLK", "CAM-48M", "Camera", 2, "Y"),
    ("HP-512-BLK", "BATT-4400", "Battery", 1, "Y"),
    ("HP-512-BLK", "ENC-AL", "Enclosure", 1, "N"),
    ("HA-128-SLV", "SOC-A17", "Silicon", 1, "Y"),
    ("HA-128-SLV", "DISP-5P8", "Display", 1, "Y"),
    ("HA-128-SLV", "DRAM-8G", "Memory", 1, "Y"),
    ("HA-128-SLV", "CAM-48M", "Camera", 1, "Y"),
    ("HA-128-SLV", "BATT-4400", "Battery", 1, "Y"),
    ("HA-128-SLV", "ENC-AL", "Enclosure", 1, "N"),
    ("HA-256-SLV", "SOC-A17", "Silicon", 1, "Y"),
    ("HA-256-SLV", "DISP-5P8", "Display", 1, "Y"),
    ("HA-256-SLV", "DRAM-8G", "Memory", 1, "Y"),
    ("HA-256-SLV", "CAM-48M", "Camera", 1, "Y"),
    ("HA-256-SLV", "BATT-4400", "Battery", 1, "Y"),
    ("HA-256-SLV", "ENC-AL", "Enclosure", 1, "N"),
    ("OB2-WHT", "ACOUS-D2", "Acoustics", 2, "Y"),
    ("OB2-WHT", "CHG-CASE", "Mechanical", 1, "N"),
    ("OB2-WHT", "BATT-90", "Battery", 3, "Y"),
    ("OB2-BLK", "ACOUS-D2", "Acoustics", 2, "Y"),
    ("OB2-BLK", "CHG-CASE", "Mechanical", 1, "N"),
    ("OB2-BLK", "BATT-90", "Battery", 3, "Y"),
]

# component -> (suppliers, base weekly committed units, lead_time_days, ramp per week)
SUPPLY = {
    "SOC-A19": (["Kestrel Semiconductor"], 15200, 84, 900),
    "SOC-A17": (["Kestrel Semiconductor", "Nandi Micro"], 27000, 70, 200),
    "DISP-6P1": (["Lumen Display", "Sunrise Panel"], 16800, 56, 850),
    "DISP-5P8": (["Sunrise Panel"], 26500, 49, 150),
    "DRAM-8G": (["Nandi Micro", "Anvil Memory"], 52000, 42, 300),
    "CAM-48M": (["Optiq Imaging", "Lumen Display"], 61000, 63, 400),
    "BATT-4400": (["Voltra Cells", "Anvil Memory"], 41000, 35, 250),
    "BATT-90": (["Voltra Cells"], 150000, 28, 0),
    "ENC-AL": (["Crestline Metalworks", "Bến Cát Tooling"], 70000, 21, 0),
    "ACOUS-D2": (["Aster Acoustics"], 96000, 45, -400),
    "CHG-CASE": (["Crestline Metalworks"], 52000, 30, 0),
}

SUPPLIER_REGION = {
    "Kestrel Semiconductor": "TW",
    "Nandi Micro": "KR",
    "Anvil Memory": "US",
    "Lumen Display": "KR",
    "Sunrise Panel": "CN",
    "Optiq Imaging": "JP",
    "Voltra Cells": "CN",
    "Crestline Metalworks": "CN",
    "Bến Cát Tooling": "VN",
    "Aster Acoustics": "CN",
}

PARTNERS = [
    # id, name, site, region, lines, shifts, hours, days, oee, flex, contract_end
    ("OEM-101", "Zhengcheng Precision", "Zhengzhou", "CN", 4, 2, 10, 6, 0.82, 0.12, "2027-12-31"),
    ("OEM-102", "Vidhata Electronics", "Sriperumbudur", "IN", 4, 2, 9, 6, 0.71, 0.20, "2028-06-30"),
    ("OEM-103", "Ben Cat Assembly", "Binh Duong", "VN", 3, 2, 10, 6, 0.78, 0.15, "2027-03-31"),
]

# partner, sku, cycle_time_sec, line_yield, tooling_sets
QUALIFICATION = [
    ("OEM-101", "HP-256-BLK", 41.0, 0.945, 6),
    ("OEM-101", "HP-512-BLK", 44.0, 0.938, 4),
    ("OEM-101", "HA-128-SLV", 33.0, 0.962, 6),
    ("OEM-101", "HA-256-SLV", 34.5, 0.958, 5),
    ("OEM-102", "HP-256-BLK", 47.5, 0.902, 3),
    ("OEM-102", "HA-128-SLV", 36.0, 0.931, 4),
    ("OEM-102", "HA-256-SLV", 37.5, 0.928, 3),
    ("OEM-103", "OB2-WHT", 17.5, 0.968, 3),
    ("OEM-103", "OB2-BLK", 17.5, 0.966, 3),
    ("OEM-103", "HA-128-SLV", 38.0, 0.919, 2),
]

# program, phase, planned_start, planned_end, actual_start, actual_end,
# planned_qty, actual_qty, criteria_total, criteria_closed, partner
BUILD_EVENTS = [
    ("Halo Pro", "EVT", "2026-01-05", "2026-01-23", "2026-01-05", "2026-01-28", 600, 574, 24, 24, "OEM-101"),
    ("Halo Pro", "DVT", "2026-02-09", "2026-03-06", "2026-02-16", "2026-03-20", 2500, 2180, 31, 26, "OEM-101"),
    ("Halo Pro", "PVT", "2026-03-23", "2026-04-17", "2026-03-30", "", 8000, 3120, 28, 11, "OEM-101"),
    ("Halo Pro", "MP", "2026-04-27", "2026-05-04", "", "", 24000, 0, 18, 3, "OEM-101"),
    ("Halo Air", "PVT", "2026-01-12", "2026-02-06", "2026-01-12", "2026-02-06", 6000, 6120, 26, 26, "OEM-101"),
    ("Halo Air", "MP", "2026-02-16", "2026-03-16", "2026-02-16", "2026-03-16", 40000, 41500, 20, 20, "OEM-101"),
    ("Halo Air", "MP-Dual", "2026-03-02", "2026-03-30", "2026-03-09", "", 18000, 9400, 22, 14, "OEM-102"),
    ("Orbit Buds 2", "MP", "2025-08-11", "2025-09-15", "2025-08-11", "2025-09-15", 120000, 124000, 20, 20, "OEM-103"),
]


def write(name: str, header: list[str], rows: list) -> None:
    path = os.path.join(DATA, name)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    print(f"  wrote {name:24s} {len(rows):5d} rows")


def main() -> None:
    random.seed(SEED)
    os.makedirs(DATA, exist_ok=True)
    print("Generating dataset in", DATA)

    write("skus.csv",
          ["sku", "program", "product_family", "lifecycle_phase", "launch_date",
           "target_fpy", "std_cost_usd"],
          [list(s) for s in SKUS])

    # ---- demand plan -------------------------------------------------
    demand_rows = []
    for idx, w in enumerate(WEEKS):
        for sku, _prog, _fam, _ph, _ld, _fpy, _cost in SKUS:
            base, tier, growth = DEMAND_SHAPE[sku]
            total = max(0, base + growth * idx + random.randint(-600, 600))
            for region in REGIONS:
                units = int(total * REGION_SPLIT[region])
                commit = int(units * (0.92 if tier == 1 else 0.78 if tier == 2 else 0.65))
                demand_rows.append([week_label(w), week_start(w).isoformat(), sku, region,
                                    units, commit, tier])
    write("demand_plan.csv",
          ["week", "week_start", "sku", "region", "demand_units",
           "channel_commit_units", "priority_tier"], demand_rows)

    write("bom.csv", ["sku", "component", "commodity", "qty_per", "critical"],
          [list(b) for b in BOM])

    # ---- component supply commitments --------------------------------
    supply_rows = []
    for idx, w in enumerate(WEEKS):
        for comp, (suppliers, base, lead, ramp) in SUPPLY.items():
            total = base + ramp * idx
            # deliberate constraint events on the two long-lead flagship parts
            if comp == "SOC-A19" and w in (12, 13):
                total = int(total * 0.72)
            if comp == "DISP-6P1" and w in (14, 15):
                total = int(total * 0.80)
            for i, sup in enumerate(suppliers):
                share = 1.0 if len(suppliers) == 1 else (0.65 if i == 0 else 0.35)
                supply_rows.append([
                    week_label(w), week_start(w).isoformat(), comp, sup,
                    SUPPLIER_REGION[sup], int(total * share) + random.randint(-300, 300),
                    lead, len(suppliers)])
    write("component_supply.csv",
          ["week", "week_start", "component", "supplier", "supplier_region",
           "committed_units", "lead_time_days", "qualified_sources"], supply_rows)

    write("oem_partners.csv",
          ["partner_id", "partner_name", "site", "region", "lines", "shifts_per_day",
           "hours_per_shift", "days_per_week", "oee", "labor_flex_pct", "contract_end"],
          [list(p) for p in PARTNERS])

    write("line_qualification.csv",
          ["partner_id", "sku", "cycle_time_sec", "line_yield", "tooling_sets"],
          [list(q) for q in QUALIFICATION])

    write("build_events.csv",
          ["program", "phase", "planned_start", "planned_end", "actual_start",
           "actual_end", "planned_qty", "actual_qty", "exit_criteria_total",
           "exit_criteria_closed", "partner_id"],
          [list(b) for b in BUILD_EVENTS])

    # ---- quality records ---------------------------------------------
    defects = {
        "OEM-101": ["Display bonding void", "Camera focus drift", "Enclosure cosmetic"],
        "OEM-102": ["Solder bridge - SOC", "Antenna tune fail", "Speaker rattle"],
        "OEM-103": ["Charge case hinge", "Acoustic seal leak", "Battery contact"],
    }
    q_rows, ship_rows = [], []
    capa_seq = 1
    for idx, w in enumerate(WEEKS):
        for pid, sku, cycle, yld, _tool in QUALIFICATION:
            tested = int(random.uniform(0.55, 0.95) * (18000 if sku.startswith("OB") else 7000))
            # OEM-102 is the new dual-source site and runs a worse defect rate
            base_fail = (1 - yld) * (1.35 if pid == "OEM-102" else 1.0)
            if pid == "OEM-102" and w >= 14:
                base_fail *= 0.78  # CAPA taking effect
            failed = int(tested * base_fail * random.uniform(0.85, 1.15))
            capa_id, opened, closed = "", "", ""
            if failed / max(tested, 1) > 0.075:
                capa_id = f"CAPA-{capa_seq:03d}"
                capa_seq += 1
                opened = week_start(w).isoformat()
                if w <= 12:
                    closed = (week_start(w) + timedelta(days=random.choice([18, 24, 33]))).isoformat()
            q_rows.append([week_label(w), pid, sku, tested, failed,
                           random.choice(defects[pid]), capa_id, opened, closed])

            promised = int(tested * random.uniform(0.9, 1.0))
            slip = 0
            if pid == "OEM-102" and w in (12, 13, 14):
                slip = random.choice([2, 3, 5])
            elif random.random() < 0.11:
                slip = random.choice([1, 2])
            shipped = int(promised * (random.uniform(0.86, 0.96) if slip else random.uniform(0.985, 1.0)))
            promised_date = week_start(w) + timedelta(days=4)
            ship_rows.append([week_label(w), sku, pid, promised, shipped,
                              promised_date.isoformat(),
                              (promised_date + timedelta(days=slip)).isoformat()])
    write("quality_records.csv",
          ["week", "partner_id", "sku", "units_tested", "units_failed", "top_defect",
           "capa_id", "capa_opened", "capa_closed"], q_rows)
    write("shipments.csv",
          ["week", "sku", "partner_id", "promised_units", "shipped_units",
           "promised_ship_date", "actual_ship_date"], ship_rows)

    print("Dataset complete.")


if __name__ == "__main__":
    main()
