# SPDX-License-Identifier: MIT
"""Extended behavior tests for the load shifting package.

These tests cover the supporting modules around the scheduler
(tariff calendar, storage model, fleet, feeder, carbon ledger,
profile statistics, diagnostics, and reporting) plus facade
behavior that the main suite touches only lightly. Supporting
module checks read the shipped workspace modules directly, so
they hold for every solver layout that keeps the package.
"""

import copy
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_APP = os.environ.get("APP_DIR") or os.path.join(_HERE, "..", "workspace")
if not os.path.exists(os.path.join(_APP, "loadshift.py")):
    _APP = os.path.join(_HERE, "..")
sys.path.insert(0, os.path.abspath(_APP))

import loadshift as ls
import ls_carbon
import ls_diagnostics
import ls_feeder
import ls_fleet
import ls_profiles
import ls_reporting
import ls_storage
import ls_tariff


class TestTariffCalendar(unittest.TestCase):
    def test_band_names_follow_windows(self):
        self.assertEqual(ls_tariff.band_name(1, 70), "peak")
        self.assertEqual(ls_tariff.band_name(1, 66), "shoulder")
        self.assertEqual(ls_tariff.band_name(1, 0), "off_peak")
        self.assertEqual(ls_tariff.band_name(3, 64), "peak")
        self.assertEqual(ls_tariff.band_name(3, 87), "peak")
        self.assertEqual(ls_tariff.band_name(3, 88), "shoulder")

    def test_band_slot_counts_sum_to_horizon(self):
        for version in (1, 3):
            total = sum(
                len(ls_tariff.band_slots(version, band))
                for band in ("off_peak", "shoulder", "peak"))
            self.assertEqual(total, 96)

    def test_cheapest_and_dearest_slots(self):
        cheap = ls_tariff.cheapest_slots(3, 8)
        dear = ls_tariff.dearest_slots(3, 8)
        self.assertTrue(all(ls.tariff_table(3)[t] == 0.07 for t in cheap))
        self.assertTrue(all(ls.tariff_table(3)[t] == 0.38 for t in dear))
        self.assertEqual(cheap, sorted(cheap))

    def test_weighted_price_of_flat_profile(self):
        flat = [10.0] * 96
        self.assertAlmostEqual(
            ls_tariff.weighted_price(flat, 1),
            ls_tariff.average_price(1), places=9)

    def test_tariff_summary_prices(self):
        summary = ls_tariff.tariff_summary(3)
        self.assertEqual(summary["peak"]["price_per_kwh"], 0.38)
        self.assertEqual(summary["peak"]["slots"], 24)
        self.assertEqual(summary["off_peak"]["price_per_kwh"], 0.07)


class TestStorageModel(unittest.TestCase):
    def setUp(self):
        self.config = ls.default_config(3)

    def test_soc_after_charge_and_discharge(self):
        charged = ls_storage.soc_after(0.50, 40.0, 0.0, self.config)
        self.assertAlmostEqual(
            charged, 0.50 + 40.0 * 0.95 * 0.25 / 190.0, places=12)
        discharged = ls_storage.soc_after(0.50, 0.0, 40.0, self.config)
        self.assertAlmostEqual(
            discharged, 0.50 - 40.0 / 0.95 * 0.25 / 190.0, places=12)

    def test_usable_energy_band(self):
        self.assertAlmostEqual(
            ls_storage.usable_energy_kwh(self.config), 0.85 * 190.0, places=9)

    def test_power_for_soc_moves_round_trip(self):
        power = ls_storage.charge_power_for_soc_gain(0.10, self.config)
        self.assertAlmostEqual(
            ls_storage.soc_after(0.50, power, 0.0, self.config),
            0.60, places=12)
        power = ls_storage.discharge_power_for_soc_drop(0.10, self.config)
        self.assertAlmostEqual(
            ls_storage.soc_after(0.50, 0.0, power, self.config),
            0.40, places=12)


class TestScenarioSupport(unittest.TestCase):
    def test_fleet_summary_round3(self):
        scenario = ls.generate_scenario(7, 3)
        summary = ls_fleet.fleet_summary(scenario)
        self.assertEqual(summary["fleet_ev_count"], 40)
        self.assertGreater(summary["energy_kwh"], 80.0)
        self.assertEqual(summary["first_charging_slot"], 68)
        self.assertEqual(summary["last_charging_slot"], 91)
        self.assertGreater(summary["share_of_demand"], 0.0)

    def test_fleet_empty_round1(self):
        scenario = ls.generate_scenario(7, 1)
        self.assertEqual(ls_fleet.fleet_energy_kwh(scenario), 0.0)
        self.assertEqual(ls_fleet.charging_slots(scenario), [])

    def test_feeder_derating_slots(self):
        scenario = ls.generate_scenario(7, 3)
        self.assertEqual(
            ls_feeder.derated_slots(scenario), list(range(64, 88)))
        scenario = ls.generate_scenario(7, 1)
        self.assertEqual(ls_feeder.derated_slots(scenario), [])

    def test_profile_statistics(self):
        scenario = ls.generate_scenario(7, 4)
        summary = ls_profiles.profile_summary(scenario)
        self.assertGreater(summary["load"]["peak_kw"], 120.0)
        self.assertGreater(summary["pv_capacity_factor"], 0.1)
        self.assertLess(summary["pv_capacity_factor"], 0.6)
        curve = ls_profiles.load_duration_curve(scenario["load_kw"])
        self.assertEqual(curve, sorted(curve, reverse=True))


class TestFacadeExtended(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = ls.default_config(3)
        cls.scenario = ls.generate_scenario(7, 4)
        cls.schedule = ls.optimize(cls.scenario, cls.config)

    def test_summarize_schedule_shape(self):
        summary = ls.summarize_schedule(self.scenario, self.schedule)
        self.assertEqual(summary["round"], 4)
        self.assertGreater(summary["grid_kwh"], 0.0)
        self.assertGreater(summary["dr_kwh"], 0.0)
        self.assertAlmostEqual(
            summary["peak_grid_kw"], max(self.schedule["grid_kw"]), places=6)

    def test_carbon_ledger_matches_settlement(self):
        ledger = ls_carbon.carbon_summary(
            self.scenario, self.config, self.schedule)
        figures = ls.settle(self.scenario, self.config, self.schedule)
        self.assertAlmostEqual(ledger["carbon_kg"], figures["carbon_kg"], places=6)
        self.assertLessEqual(ledger["fraction_used"], 1.0)
        self.assertIn(ledger["band"], ("comfortable", "watch", "tight"))

    def test_diagnostics_clean_schedule(self):
        report = ls_diagnostics.diagnose_schedule(
            self.scenario, self.config, self.schedule)
        self.assertLess(report["max_balance_residual_kw"], 1e-6)
        self.assertEqual(report["soc_excursion_slots"], [])
        self.assertLess(report["soc_trace_gap"], 1e-6)
        self.assertLessEqual(
            abs(report["largest_ramp_kw"]),
            self.config["ramp_kw_per_slot"] + 1e-9)

    def test_reporting_rollups(self):
        hourly = ls_reporting.hourly_rollup(self.schedule, "grid_kw")
        self.assertEqual(len(hourly), 24)
        self.assertAlmostEqual(
            sum(hourly), sum(self.schedule["grid_kw"]) * 0.25, places=4)
        lines = ls_reporting.render_slot_table(self.schedule, 0, 4)
        self.assertEqual(len(lines), 5)

    def test_feeder_loading_within_cap(self):
        summary = ls_feeder.feeder_summary(self.scenario, self.schedule)
        self.assertLessEqual(summary["peak_loading_ratio"], 1.0 + 1e-9)
        self.assertEqual(summary["minimum_cap_kw"], 128.0)

    def test_migration_preserves_unknown_and_fills_rates(self):
        config = ls.default_config(1)
        config["site_note"] = "north depot"
        migrated = ls.migrate_config(config)
        self.assertEqual(migrated["site_note"], "north depot")
        self.assertEqual(migrated["demand_rate_per_kw"], 0.35)
        self.assertEqual(migrated["carbon_factor_kg_per_kwh"], 0.55)
        self.assertEqual(config["version"], 1)

    def test_migration_rejects_bad_documents(self):
        for bad in (None, [], {"version": 9}, {}):
            with self.assertRaises(ValueError) as ctx:
                ls.migrate_config(bad)
            self.assertIn("E_MIGRATION", str(ctx.exception))
        config = ls.default_config(3)
        config["initial_soc"] = 1.5
        with self.assertRaises(ValueError):
            ls.migrate_config(config)

    def test_checkpoint_prefix_hash_definition(self):
        checkpoint = ls.make_checkpoint(
            self.scenario, self.config, self.schedule, 48)
        padded = {
            field: checkpoint["prefix"][field] + [0.0] * 48
            for field in ls.SCHEDULE_FIELDS
        }
        self.assertEqual(checkpoint["prefix_hash"], ls.schedule_hash(padded))

    def test_resume_round_mismatch_rejected(self):
        checkpoint = ls.make_checkpoint(
            self.scenario, self.config, self.schedule, 48)
        other = ls.generate_scenario(7, 3)
        with self.assertRaises(ValueError):
            ls.resume_schedule(checkpoint, other, self.config)

    def test_validate_rejects_ramp_and_carbon_together(self):
        broken = copy.deepcopy(self.schedule)
        broken["grid_kw"][20] += 100.0
        codes = [row["code"] for row in ls.validate_schedule(
            self.scenario, self.config, broken)]
        self.assertIn("E_RAMP", codes)

    def test_optimize_with_v1_config(self):
        scenario = ls.generate_scenario(7, 2)
        schedule = ls.optimize(scenario, ls.default_config(1))
        self.assertEqual(
            ls.validate_schedule(scenario, self.config, schedule), [])


if __name__ == "__main__":
    unittest.main()
