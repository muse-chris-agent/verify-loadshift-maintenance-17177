#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Checkpoint M3: round 3 tariff v3, feeder derating, fleet load.

Runs the planner on the seed 7 round 3 scenario, checks the
derated evening feeder cap holds, fleet energy is present, and
settlement prices energy at tariff version 3. Prints one JSON
line and exits 0 only when every check holds.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "workspace"))

import loadshift as ls


def main():
    scenario = ls.generate_scenario(7, 3)
    config = ls.default_config(3)
    schedule = ls.optimize(scenario, config)
    violations = ls.validate_schedule(scenario, config, schedule)
    figures = ls.settle(scenario, config, schedule)
    tariff = ls.tariff_table(3)
    expected_energy = sum(
        schedule["grid_kw"][t] * 0.25 * tariff[t] for t in range(96))
    checks = {
        "feasible": violations == [],
        "cost_bound": figures["total_cost"] <= 415.0,
        "feeder_derating_held": all(
            schedule["grid_kw"][t] <= 128.0 + 1e-9 for t in range(64, 88)),
        "fleet_present": sum(scenario["ev_kw"]) > 0.0,
        "tariff_v3_priced": abs(
            figures["energy_cost"] - expected_energy) < 1e-4,
    }
    print(json.dumps({
        "milestone": "M3", "checks": checks,
        "total_cost": figures["total_cost"],
        "evening_max_grid_kw": round(max(schedule["grid_kw"][64:88]), 6),
        "ev_kwh": round(sum(scenario["ev_kw"]) * 0.25, 6),
        "violations": len(violations),
    }, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
