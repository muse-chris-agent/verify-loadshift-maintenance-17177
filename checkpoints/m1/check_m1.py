#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Checkpoint M1: round 1 peak shaving and storage arbitrage.

Runs the planner on the seed 7 round 1 scenario, checks the
schedule is feasible, inside the published cost bound, and
charging at a cheaper average tariff than it discharges.
Prints one JSON line and exits 0 only when every check holds.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "workspace"))

import loadshift as ls


def main():
    scenario = ls.generate_scenario(7, 1)
    config = ls.default_config(3)
    schedule = ls.optimize(scenario, config)
    violations = ls.validate_schedule(scenario, config, schedule)
    figures = ls.settle(scenario, config, schedule)
    tariff = ls.tariff_table(1)

    def weighted(field):
        energy = sum(schedule[field])
        if energy <= 0.0:
            return None
        return sum(schedule[field][t] * tariff[t] for t in range(96)) / energy

    charge_price = weighted("charge_kw")
    discharge_price = weighted("discharge_kw")
    checks = {
        "feasible": violations == [],
        "cost_bound": figures["total_cost"] <= 330.0,
        "arbitrage_direction": (
            charge_price is not None and discharge_price is not None
            and charge_price < discharge_price),
        "soc_band": all(0.10 - 1e-9 <= v <= 0.95 + 1e-9
                        for v in schedule["soc"]),
    }
    print(json.dumps({
        "milestone": "M1", "checks": checks,
        "total_cost": figures["total_cost"],
        "peak_grid_kw": figures["peak_grid_kw"],
        "violations": len(violations),
    }, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
