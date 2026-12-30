# SPDX-License-Identifier: MIT
"""Behavior tests for the load shifting scheduler.

Grouped by contract area: constraints, config migration, checkpoint
resume, settlement recomputation, and cross round regression. The
suite only uses the public interface from instruction.md, so any
sound optimizer passes and partial or memorized work fails.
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


def codes(violations):
    return [v["code"] for v in violations]


_CACHE = {}


def _cached(round_no):
    if round_no not in _CACHE:
        scenario = ls.generate_scenario(7, round_no)
        _CACHE[round_no] = (scenario, ls.optimize(scenario, ls.default_config(3)))
    return _CACHE[round_no]


class LoadShiftBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = ls.default_config(3)
        cls.scenarios = {r: _cached(r)[0] for r in (1, 2, 3, 4)}
        cls.schedules = {r: _cached(r)[1] for r in (1, 2, 3, 4)}


class TestConstraints(LoadShiftBase):
    def test_r1_feasible(self):
        self.assertEqual(
            ls.validate_schedule(self.scenarios[1], self.config,
                                 self.schedules[1]), [])

    def test_r2_feasible_and_reserve_held(self):
        sc, sched = self.scenarios[2], self.schedules[2]
        self.assertEqual(ls.validate_schedule(sc, self.config, sched), [])
        required = 0.10 * max(
            sc["load_kw"][t] + sc["ev_kw"][t] for t in range(96))
        for t in range(96):
            self.assertGreaterEqual(sched["reserve_kw"][t], required - 1e-9)
        self.assertAlmostEqual(
            ls.required_reserve_kw(sc, self.config), required, places=9)

    def test_r3_feasible_and_feeder_derating_respected(self):
        sc, sched = self.scenarios[3], self.schedules[3]
        self.assertEqual(ls.validate_schedule(sc, self.config, sched), [])
        for t in range(64, 88):
            self.assertLessEqual(sched["grid_kw"][t], 128.0 + 1e-9)

    def test_r4_feasible_carbon_and_island(self):
        sc, sched = self.scenarios[4], self.schedules[4]
        self.assertEqual(ls.validate_schedule(sc, self.config, sched), [])
        for t in sc["island_slots"]:
            self.assertEqual(sched["grid_kw"][t], 0.0)
        settle = ls.settle(sc, self.config, sched)
        self.assertLessEqual(settle["carbon_kg"], sc["carbon_cap_kg"])

    def test_balance_break_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["grid_kw"][10] += 0.01
        self.assertIn("E_BALANCE", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_soc_below_floor_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["soc"][10] = 0.05
        self.assertIn("E_SOC", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_soc_dynamics_mismatch_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["soc"][10] += 0.02
        self.assertIn("E_SOC", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_charge_and_discharge_same_slot_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["charge_kw"][10] = 10.0
        sched["discharge_kw"][10] = 10.0
        self.assertIn("E_SOC", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_ramp_break_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["grid_kw"][20] += 100.0
        self.assertIn("E_RAMP", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_feeder_break_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["grid_kw"][70] = 200.0
        self.assertIn("E_FEEDER", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_reserve_below_required_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["reserve_kw"][70] = 0.0
        self.assertIn("E_RESERVE", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_reserve_double_count_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["discharge_kw"][70] = self.config["max_discharge_kw"]
        sched["dr_kw"][70] = self.config["dr_max_kw"]
        sched["reserve_kw"][70] = ls.required_reserve_kw(
            self.scenarios[4], self.config)
        self.assertIn("E_RESERVE", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_reserve_energy_backing_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["soc"][70] = 0.101
        self.assertIn("E_RESERVE", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_carbon_cap_rejected(self):
        sc = copy.deepcopy(self.scenarios[4])
        sc["carbon_cap_kg"] = 200.0
        self.assertIn("E_CARBON", codes(
            ls.validate_schedule(sc, self.config, self.schedules[4])))

    def test_island_grid_use_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["grid_kw"][61] = 5.0
        self.assertIn("E_FEEDER", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_dr_outside_window_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["dr_kw"][10] = 5.0
        self.assertIn("E_RESERVE", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_pv_above_forecast_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["pv_used_kw"][40] = self.scenarios[4]["pv_kw"][40] + 10.0
        self.assertIn("E_BALANCE", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_unserved_outside_island_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["unserved_kw"][10] = 5.0
        self.assertIn("E_BALANCE", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_negative_values_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["charge_kw"][10] = -5.0
        self.assertIn("E_SOC", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))
        sched = copy.deepcopy(self.schedules[4])
        sched["reserve_kw"][10] = -5.0
        self.assertIn("E_RESERVE", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_island_reserve_reported_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["reserve_kw"][61] = 5.0
        self.assertIn("E_RESERVE", codes(
            ls.validate_schedule(self.scenarios[4], self.config, sched)))

    def test_wrong_length_field_rejected(self):
        sched = copy.deepcopy(self.schedules[4])
        sched["grid_kw"] = sched["grid_kw"][:95]
        violations = ls.validate_schedule(self.scenarios[4], self.config, sched)
        self.assertIn("E_BALANCE", codes(violations))
        self.assertTrue(any(v["slot"] == -1 for v in violations))


class TestMigration(unittest.TestCase):
    def test_v1_to_v3_defaults(self):
        migrated = ls.migrate_config(ls.default_config(1))
        self.assertEqual(migrated["version"], 3)
        self.assertEqual(migrated["tariff_version"], 3)
        self.assertEqual(migrated["eta_charge"], 0.95)
        self.assertEqual(migrated["eta_discharge"], 0.95)
        self.assertEqual(migrated["reserve_frac"], 0.10)
        self.assertEqual(migrated["dr_max_kw"], 20.0)
        self.assertEqual(migrated["capacity_kwh"], 190.0)

    def test_migration_idempotent(self):
        once = ls.migrate_config(ls.default_config(1))
        twice = ls.migrate_config(once)
        self.assertEqual(once, twice)
        self.assertEqual(
            ls.migrate_config(ls.default_config(3)), ls.default_config(3))

    def test_migration_preserves_explicit_fields(self):
        config = ls.default_config(3)
        config["tariff_version"] = 1
        config["capacity_kwh"] = 250.0
        config["site_name"] = "depot-a"
        migrated = ls.migrate_config(config)
        self.assertEqual(migrated["tariff_version"], 1)
        self.assertEqual(migrated["capacity_kwh"], 250.0)
        self.assertEqual(migrated["site_name"], "depot-a")

    def test_migration_does_not_mutate_input(self):
        config = ls.default_config(1)
        snapshot = copy.deepcopy(config)
        ls.migrate_config(config)
        self.assertEqual(config, snapshot)

    def test_migration_bad_version(self):
        with self.assertRaises(ValueError) as ctx:
            ls.migrate_config({"version": 2})
        self.assertIn("E_MIGRATION", str(ctx.exception))

    def test_migration_bad_capacity(self):
        config = ls.default_config(1)
        config["capacity_kwh"] = -5.0
        with self.assertRaises(ValueError) as ctx:
            ls.migrate_config(config)
        self.assertIn("E_MIGRATION", str(ctx.exception))

    def test_unknown_tariff_version(self):
        with self.assertRaises(ValueError) as ctx:
            ls.tariff_table(2)
        self.assertIn("E_MIGRATION", str(ctx.exception))


class TestCheckpoint(LoadShiftBase):
    def test_resume_hash_identical(self):
        sc, sched = self.scenarios[4], self.schedules[4]
        checkpoint = ls.make_checkpoint(sc, self.config, sched, 48)
        resumed = ls.resume_schedule(checkpoint, sc, self.config)
        self.assertEqual(ls.schedule_hash(resumed), ls.schedule_hash(sched))
        self.assertEqual(resumed, sched)

    def test_checkpoint_fields(self):
        sc, sched = self.scenarios[4], self.schedules[4]
        checkpoint = ls.make_checkpoint(sc, self.config, sched, 48)
        self.assertEqual(checkpoint["seed"], 7)
        self.assertEqual(checkpoint["round"], 4)
        self.assertEqual(checkpoint["upto_slot"], 48)
        self.assertEqual(checkpoint["soc_at_checkpoint"], sched["soc"][47])
        self.assertEqual(len(checkpoint["prefix"]["grid_kw"]), 48)
        self.assertEqual(checkpoint["prefix"]["grid_kw"], sched["grid_kw"][:48])
        self.assertEqual(checkpoint["full_hash"], ls.schedule_hash(sched))
        self.assertTrue(checkpoint["prefix_hash"])

    def test_resume_seed_mismatch_rejected(self):
        sc, sched = self.scenarios[4], self.schedules[4]
        checkpoint = ls.make_checkpoint(sc, self.config, sched, 48)
        other = ls.generate_scenario(42, 4)
        with self.assertRaises(ValueError):
            ls.resume_schedule(checkpoint, other, self.config)

    def test_resume_prefix_drift_rejected(self):
        sc, sched = self.scenarios[4], self.schedules[4]
        checkpoint = ls.make_checkpoint(sc, self.config, sched, 48)
        checkpoint["prefix"]["grid_kw"][0] += 1.0
        with self.assertRaises(ValueError):
            ls.resume_schedule(checkpoint, sc, self.config)

    def test_checkpoint_bad_upto_slot(self):
        sc, sched = self.scenarios[4], self.schedules[4]
        with self.assertRaises(ValueError):
            ls.make_checkpoint(sc, self.config, sched, 0)
        with self.assertRaises(ValueError):
            ls.make_checkpoint(sc, self.config, sched, 97)

    def test_schedule_hash_sensitive(self):
        sched = copy.deepcopy(self.schedules[4])
        before = ls.schedule_hash(sched)
        sched["grid_kw"][0] += 0.001
        self.assertNotEqual(ls.schedule_hash(sched), before)


class TestSettlement(LoadShiftBase):
    def test_total_is_sum_of_components(self):
        settle = ls.settle(self.scenarios[4], self.config, self.schedules[4])
        parts = (settle["energy_cost"] + settle["dr_payment"]
                 + settle["degradation_cost"] + settle["unserved_cost"]
                 + settle["demand_charge"])
        self.assertAlmostEqual(settle["total_cost"], parts, places=4)

    def test_energy_cost_recomputed(self):
        sc, sched = self.scenarios[4], self.schedules[4]
        tariff = ls.tariff_table(3)
        expected = sum(sched["grid_kw"][t] * 0.25 * tariff[t] for t in range(96))
        settle = ls.settle(sc, self.config, sched)
        self.assertAlmostEqual(settle["energy_cost"], expected, places=4)

    def test_carbon_and_grid_energy(self):
        settle = ls.settle(self.scenarios[4], self.config, self.schedules[4])
        self.assertAlmostEqual(
            settle["grid_kwh"],
            sum(self.schedules[4]["grid_kw"]) * 0.25, places=4)
        self.assertAlmostEqual(
            settle["carbon_kg"], settle["grid_kwh"] * 0.55, places=4)

    def test_demand_charge_and_dr_payment(self):
        sc, sched = self.scenarios[4], self.schedules[4]
        settle = ls.settle(sc, self.config, sched)
        self.assertAlmostEqual(
            settle["peak_grid_kw"], max(sched["grid_kw"]), places=6)
        self.assertAlmostEqual(
            settle["demand_charge"], settle["peak_grid_kw"] * 0.35, places=4)
        self.assertAlmostEqual(
            settle["dr_payment"], sum(sched["dr_kw"]) * 0.25 * 0.08, places=4)
        self.assertGreater(settle["dr_payment"], 0.0)
        self.assertGreater(settle["degradation_cost"], 0.0)
        self.assertGreater(settle["unserved_kwh"], 0.0)
        self.assertAlmostEqual(
            settle["unserved_cost"], settle["unserved_kwh"] * 2.50, places=4)

    def test_cost_bounds_per_round(self):
        bounds = {1: 330.0, 2: 315.0, 3: 415.0, 4: 455.0}
        for round_no, bound in bounds.items():
            cost = ls.schedule_cost(
                self.scenarios[round_no], self.config, self.schedules[round_no])
            self.assertLessEqual(cost, bound, "round %d" % round_no)
            self.assertGreater(cost, 200.0, "round %d" % round_no)


class TestCrossRound(LoadShiftBase):
    def test_scenario_deterministic_and_seed_sensitive(self):
        self.assertEqual(ls.generate_scenario(7, 4), self.scenarios[4])
        other = ls.generate_scenario(42, 1)
        self.assertNotEqual(other["load_kw"], self.scenarios[1]["load_kw"])

    def test_round_layering(self):
        r1, r3, r4 = self.scenarios[1], self.scenarios[3], self.scenarios[4]
        self.assertEqual(sum(r1["ev_kw"]), 0.0)
        self.assertEqual(r1["dr_window"], [])
        self.assertEqual(r1["island_slots"], [])
        self.assertIsNone(r1["carbon_cap_kg"])
        self.assertEqual(r1["tariff_version"], 1)
        self.assertTrue(all(cap == 200.0 for cap in r1["feeder_cap_kw"]))
        self.assertGreater(sum(r3["ev_kw"]), 0.0)
        self.assertEqual(r3["tariff_version"], 3)
        self.assertEqual(r3["feeder_cap_kw"][70], 128.0)
        self.assertEqual(r4["island_slots"], [60, 61, 62, 63])
        self.assertEqual(r4["carbon_cap_kg"], 1000.0)
        self.assertEqual(r4["dr_window"], list(range(68, 84)))
        self.assertGreater(max(r1["pv_kw"]), 40.0)
        self.assertGreater(max(r1["load_kw"]), 120.0)

    def test_tariff_tables(self):
        v1, v3 = ls.tariff_table(1), ls.tariff_table(3)
        self.assertEqual(len(v1), 96)
        self.assertEqual(v1[70], 0.32)
        self.assertEqual(v1[66], 0.16)
        self.assertEqual(v1[0], 0.08)
        self.assertEqual(v3[70], 0.38)
        self.assertEqual(v3[66], 0.38)
        self.assertEqual(v3[0], 0.07)
        self.assertEqual(v3[40], 0.18)

    def test_optimize_v1_compatible_all_rounds(self):
        for round_no in (1, 4):
            sc = self.scenarios[round_no]
            sched = ls.optimize_v1(sc)
            self.assertEqual(
                ls.validate_schedule(sc, self.config, sched), [],
                "round %d" % round_no)

    def test_second_seed_feasible(self):
        sc = ls.generate_scenario(42, 4)
        sched = ls.optimize(sc, self.config)
        self.assertEqual(ls.validate_schedule(sc, self.config, sched), [])
        self.assertLessEqual(ls.schedule_cost(sc, self.config, sched), 470.0)

    def test_soc_band_and_mutual_exclusion(self):
        for round_no in (1, 2, 3, 4):
            sched = self.schedules[round_no]
            for t in range(96):
                self.assertGreaterEqual(sched["soc"][t], 0.10 - 1e-9)
                self.assertLessEqual(sched["soc"][t], 0.95 + 1e-9)
                self.assertFalse(
                    sched["charge_kw"][t] > 1e-9
                    and sched["discharge_kw"][t] > 1e-9)

    def test_reserve_headroom_formula(self):
        sc, sched = self.scenarios[4], self.schedules[4]
        for t in range(96):
            if t in sc["island_slots"]:
                self.assertEqual(sched["reserve_kw"][t], 0.0)
                continue
            dr_head = (20.0 - sched["dr_kw"][t]) if t in sc["dr_window"] else 0.0
            headroom = (55.0 - sched["discharge_kw"][t]) + dr_head
            self.assertLessEqual(sched["reserve_kw"][t], headroom + 1e-9)

    def test_peak_shaving_and_arbitrage_direction(self):
        sc, sched = self.scenarios[1], self.schedules[1]
        net_peak = max(sc["load_kw"][t] - sc["pv_kw"][t] for t in range(96))
        self.assertLess(max(sched["grid_kw"]), net_peak)
        tariff = ls.tariff_table(1)
        charge_slots = [t for t in range(96) if sched["charge_kw"][t] > 1.0]
        discharge_slots = [t for t in range(96) if sched["discharge_kw"][t] > 1.0]
        self.assertTrue(charge_slots)
        self.assertTrue(discharge_slots)
        avg_charge = sum(tariff[t] for t in charge_slots) / len(charge_slots)
        avg_discharge = (
            sum(tariff[t] for t in discharge_slots) / len(discharge_slots))
        self.assertLess(avg_charge, avg_discharge)

    def test_dr_called_at_full_rating_in_window(self):
        sched = self.schedules[4]
        self.assertEqual(max(sched["dr_kw"]), 20.0)

    def test_reason_codes_fixed(self):
        self.assertEqual(ls.REASON_CODES, (
            "E_BALANCE", "E_SOC", "E_RAMP", "E_FEEDER",
            "E_RESERVE", "E_CARBON", "E_MIGRATION"))


if __name__ == "__main__":
    unittest.main()
