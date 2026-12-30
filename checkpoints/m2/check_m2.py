#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Checkpoint M2: round 2 reserve, demand response, migration.

Runs the planner on the seed 7 round 2 scenario, checks reserve
is held at the required level without double counting, demand
response energy is called inside its window, and config
migration from v1 to v3 is idempotent with the tariff upgrade.
Prints one JSON line and exits 0 only when every check holds.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "workspace"))

import loadshift as ls


def main():
    scenario = ls.generate_scenario(7, 2)
    config = ls.default_config(3)
    schedule = ls.optimize(scenario, config)
    violations = ls.validate_schedule(scenario, config, schedule)
    required = ls.required_reserve_kw(scenario, config)
    migrated = ls.migrate_config(ls.default_config(1))
    checks = {
        "feasible": violations == [],
        "cost_bound": ls.schedule_cost(scenario, config, schedule) <= 315.0,
        "reserve_held": all(
            schedule["reserve_kw"][t] >= required - 1e-9 for t in range(96)),
        "dr_called_in_window": (
            sum(schedule["dr_kw"]) > 0.0
            and all(schedule["dr_kw"][t] == 0.0
                    for t in range(96) if t not in scenario["dr_window"])),
        "migration_idempotent": ls.migrate_config(migrated) == migrated,
        "migration_tariff_upgraded": migrated["tariff_version"] == 3,
    }
    print(json.dumps({
        "milestone": "M2", "checks": checks,
        "required_reserve_kw": round(required, 6),
        "dr_kwh": round(sum(schedule["dr_kw"]) * 0.25, 6),
        "violations": len(violations),
    }, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
