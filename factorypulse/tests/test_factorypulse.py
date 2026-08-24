"""Test suite - stdlib unittest, no external runner needed.

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from factorypulse import (capacity, dataio, delivery, input_plan, npi, oem,
                          planning, quality, report, supply_chain)
from factorypulse.config import SOURCING_POLICY, TARGETS


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = dataio.load_context()
        cls.result = planning.run_plan(cls.ctx)


class TestCapacity(Base):
    def test_effective_capacity_applies_oee(self):
        caps = capacity.partner_capacity(self.ctx)
        p = self.ctx.partner_index["OEM-101"]
        raw = (p["lines"] * p["shifts_per_day"] * p["hours_per_shift"]
               * p["days_per_week"] * 3600)
        self.assertAlmostEqual(caps["OEM-101"].line_seconds, raw * p["oee"], places=3)
        self.assertLess(caps["OEM-101"].line_seconds, raw,
                        "OEE must reduce theoretical capacity")

    def test_rate_accounts_for_yield(self):
        rate = capacity.sku_rate(self.ctx, "OEM-101", "HP-256-BLK")
        qual = next(q for q in self.ctx.qualification
                    if q["partner_id"] == "OEM-101" and q["sku"] == "HP-256-BLK")
        self.assertAlmostEqual(rate, qual["line_yield"] / qual["cycle_time_sec"])

    def test_unqualified_pairing_has_no_rate(self):
        self.assertEqual(capacity.sku_rate(self.ctx, "OEM-103", "HP-512-BLK"), 0.0)

    def test_plan_never_exceeds_available_line_seconds(self):
        caps = capacity.partner_capacity(self.ctx)
        for row in capacity.utilisation(self.result["plan"], self.ctx):
            self.assertLessEqual(
                row["line_seconds_used"],
                caps[row["partner_id"]].line_seconds + 1.0,
                f"{row['partner_id']} overloaded in {row['week']}")
            self.assertLessEqual(row["utilisation"], 1.0001)


class TestInputPlan(Base):
    def test_priority_weights_sum_to_one(self):
        from factorypulse.config import (PRIORITY_WEIGHTS, READINESS_WEIGHTS,
                                         SCORECARD_WEIGHTS)
        for weights in (PRIORITY_WEIGHTS, SCORECARD_WEIGHTS, READINESS_WEIGHTS):
            self.assertAlmostEqual(sum(weights.values()), 1.0, places=6)

    def test_npi_tier_one_outranks_mature_tier_three(self):
        ranks = {}
        for row in self.result["sku_plan"]:
            ranks.setdefault(row["sku"], []).append(row["rank"])
        avg = {sku: sum(v) / len(v) for sku, v in ranks.items()}
        self.assertLess(avg["HP-256-BLK"], avg["OB2-WHT"],
                        "launch-tier NPI SKU must outrank mature replenishment")

    def test_material_feasibility_is_bounded_by_the_scarcest_component(self):
        available = {"SOC-A19": 100, "DISP-6P1": 40, "DRAM-8G": 500,
                     "CAM-48M": 500, "BATT-4400": 500, "ENC-AL": 500}
        feasible, binding, gap = input_plan.consume_materials(
            self.ctx, "HP-256-BLK", 200, available)
        self.assertEqual(feasible, 40)
        self.assertEqual(binding, "DISP-6P1")
        self.assertEqual(gap, 160)

    def test_multi_quantity_bom_lines_divide_correctly(self):
        # HP-512-BLK uses 2x DRAM-8G per unit
        available = {"SOC-A19": 100, "DISP-6P1": 100, "DRAM-8G": 50,
                     "CAM-48M": 500, "BATT-4400": 500, "ENC-AL": 500}
        feasible, binding, _ = input_plan.consume_materials(
            self.ctx, "HP-512-BLK", 100, available)
        self.assertEqual(feasible, 25)
        self.assertEqual(binding, "DRAM-8G")

    def test_material_draw_matches_the_build(self):
        """Every planned unit consumes exactly its bill of materials."""
        planned: dict[str, int] = {}
        for r in self.result["sku_plan"]:
            planned[r["sku"]] = planned.get(r["sku"], 0) + r["planned_units"]
        drawn: dict[tuple[str, str], int] = {}
        for line in self.result["ledger"]:
            drawn[(line["sku"], line["component"])] = (
                drawn.get((line["sku"], line["component"]), 0) + line["consumed"])
        for (sku, comp), consumed in drawn.items():
            qty = next(b["qty_per"] for b in self.ctx.bom_for(sku)
                       if b["component"] == comp)
            self.assertEqual(consumed, planned[sku] * qty,
                             f"{sku}/{comp} draw does not match the build")

    def test_no_component_is_over_consumed(self):
        for line in self.result["ledger"]:
            self.assertGreaterEqual(line["remaining_after"], 0,
                                    f"{line['component']} went negative")


class TestPlanning(Base):
    def test_plan_never_builds_more_than_needed(self):
        for r in self.result["sku_plan"]:
            self.assertLessEqual(r["planned_units"], r["gross_need"])
            self.assertLessEqual(r["planned_units"], r["material_feasible_units"])

    def test_backlog_rolls_forward(self):
        weeks = self.ctx.weeks
        by_key = {(r["week"], r["sku"]): r for r in self.result["sku_plan"]}
        for prev, nxt in zip(weeks, weeks[1:]):
            for sku in {s["sku"] for s in self.ctx.skus}:
                self.assertEqual(by_key[(nxt, sku)]["opening_backlog"],
                                 by_key[(prev, sku)]["closing_backlog"])

    def test_shortfall_always_carries_a_reason(self):
        for r in self.result["sku_plan"]:
            if r["planned_units"] < r["gross_need"]:
                self.assertNotEqual(r["binding_constraint"], "demand")

    def test_dual_source_floor_is_honoured(self):
        placed = {(r["week"], r["sku"], r["partner_id"]): r["planned_units"]
                  for r in self.result["plan"]}
        feasible = {(r["week"], r["sku"]): r["material_feasible_units"]
                    for r in self.result["sku_plan"]}
        for sku, policy in SOURCING_POLICY.items():
            for pid, share in policy.items():
                for week in self.ctx.weeks:
                    target = int(feasible[(week, sku)] * share)
                    if target <= 0:
                        continue
                    self.assertGreaterEqual(
                        placed.get((week, sku, pid), 0), min(target, 1),
                        f"{sku} floor at {pid} missed in {week}")

    def test_summary_totals_reconcile(self):
        s = planning.plan_summary(self.result)
        self.assertEqual(s["planned_units"],
                         sum(r["planned_units"] for r in self.result["plan"]))
        self.assertEqual(s["demand_units"],
                         sum(d["demand_units"] for d in self.ctx.demand))


class TestQualityAndDelivery(Base):
    def test_fpy_and_dppm_agree(self):
        for row in quality.fpy_by_partner_sku(self.ctx):
            self.assertAlmostEqual(row["fpy"] + row["dppm"] / 1_000_000, 1.0, places=3)

    def test_pareto_is_cumulative(self):
        rows = quality.defect_pareto(self.ctx)
        shares = [r["cumulative_share"] for r in rows]
        self.assertEqual(shares, sorted(shares))
        self.assertLessEqual(shares[-1], 1.0001)

    def test_otif_requires_on_time_and_in_full(self):
        for r in delivery.shipment_detail(self.ctx):
            self.assertEqual(r["otif"], r["on_time"] and r["in_full"])

    def test_late_shipment_is_never_on_time(self):
        for r in delivery.shipment_detail(self.ctx):
            if r["slip_days"] > 0:
                self.assertFalse(r["on_time"])


class TestPartnersAndReadiness(Base):
    def test_scorecard_bounded_and_graded(self):
        for c in oem.scorecards(self.ctx, self.result):
            self.assertTrue(0.0 <= c["score"] <= 1.0)
            self.assertIn(c["grade"], {"A", "B", "C", "D"})

    def test_worst_partner_is_flagged(self):
        cards = oem.scorecards(self.ctx, self.result)
        worst = cards[-1]
        self.assertTrue(worst["flags"], "a bottom-ranked partner must carry flags")

    def test_overloaded_site_raises_a_capacity_action(self):
        cards = oem.scorecards(self.ctx, self.result)
        actions = oem.sourcing_actions(self.ctx, cards)
        hot = [c for c in cards if c["avg_utilisation"] > TARGETS["utilisation_high"]]
        if hot:
            self.assertTrue(any(a["type"] == "Capacity" for a in actions))

    def test_single_source_skus_raise_second_source_actions(self):
        actions = oem.sourcing_actions(self.ctx, oem.scorecards(self.ctx, self.result))
        subjects = {a["subject"] for a in actions if a["type"] == "Second source"}
        self.assertIn("HP-512-BLK", subjects)

    def test_readiness_band_matches_index(self):
        for r in npi.readiness(self.ctx, self.result):
            if r["readiness_index"] >= 0.85:
                self.assertEqual(r["status"], "GREEN")
            elif r["readiness_index"] >= 0.70:
                self.assertEqual(r["status"], "AMBER")
            else:
                self.assertEqual(r["status"], "RED")

    def test_slipped_gate_moves_the_exposed_launch_date(self):
        rows = {r["program"]: r for r in npi.readiness(self.ctx, self.result)}
        halo = rows["Halo Pro"]
        self.assertGreater(halo["slip_days"], 0)
        self.assertGreater(halo["exposed_launch"], halo["planned_launch"])

    def test_completed_program_is_green(self):
        rows = {r["program"]: r for r in npi.readiness(self.ctx, self.result)}
        self.assertEqual(rows["Orbit Buds 2"]["status"], "GREEN")


class TestSupplyChain(Base):
    def test_single_source_scores_higher_risk_than_dual(self):
        rows = {r["component"]: r for r in
                supply_chain.component_risk(self.ctx, self.result)}
        self.assertGreater(rows["SOC-A19"]["risk_score"], rows["DRAM-8G"]["risk_score"])

    def test_risk_score_is_bounded(self):
        for r in supply_chain.component_risk(self.ctx, self.result):
            self.assertTrue(0.0 <= r["risk_score"] <= 1.0)

    def test_regional_shares_sum_to_one(self):
        shares = sum(r["share"] for r in supply_chain.regional_concentration(self.ctx))
        self.assertAlmostEqual(shares, 1.0, places=2)


class TestReporting(Base):
    def test_bundle_has_every_section(self):
        bundle = report.build_bundle(self.ctx)
        for key in ("summary", "programs", "constraint_mix", "scorecards", "gates",
                    "readiness", "risk", "availability", "actions"):
            self.assertIn(key, bundle)
            self.assertTrue(bundle[key])

    def test_actions_are_uniquely_identified_and_ordered(self):
        bundle = report.build_bundle(self.ctx)
        ids = [a["id"] for a in bundle["actions"]]
        self.assertEqual(len(ids), len(set(ids)))
        severities = [a["severity"] for a in bundle["actions"]]
        rank = [report.SEVERITY_ORDER[s] for s in severities]
        self.assertEqual(rank, sorted(rank))

    def test_html_renders_every_partner_and_program(self):
        bundle = report.build_bundle(self.ctx)
        page = report.render_html(self.ctx, bundle)
        for p in self.ctx.partners:
            self.assertIn(p["partner_name"], page)
        for r in bundle["readiness"]:
            self.assertIn(r["program"], page)
        self.assertIn("<!doctype html>", page)


if __name__ == "__main__":
    unittest.main(verbosity=2)
