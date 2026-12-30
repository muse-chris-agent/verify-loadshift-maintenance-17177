#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Checkpoint M4: round 4 carbon cap, islanding, resume identity.

Runs the planner on the seed 7 round 4 scenario, checks island
slots draw no grid power, total carbon stays under the cap, and
a snapshot taken at slot 48 resumes to a hash identical
schedule. Prints one JSON line and exits 0 only when every
check holds.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "workspace"))

import loadshift as ls


def main():
    scenario = ls.generate_scenario(7, 4)
    config = ls.default_config(3)
    schedule = ls.optimize(scenario, config)
    violations = ls.validate_schedule(scenario, config, schedule)
    figures = ls.settle(scenario, config, schedule)
    snapshot = ls.make_checkpoint(scenario, config, schedule, 48)
    resumed = ls.resume_schedule(snapshot, scenario, config)
    checks = {
        "feasible": violations == [],
        "cost_bound": figures["total_cost"] <= 455.0,
        "island_grid_zero": all(
            schedule["grid_kw"][t] == 0.0 for t in scenario["island_slots"]),
        "carbon_under_cap": figures["carbon_kg"] <= scenario["carbon_cap_kg"],
        "resume_hash_match": (
            ls.schedule_hash(resumed) == ls.schedule_hash(schedule)),
    }
    print(json.dumps({
        "milestone": "M4", "checks": checks,
        "total_cost": figures["total_cost"],
        "carbon_kg": figures["carbon_kg"],
        "unserved_kwh": figures["unserved_kwh"],
        "violations": len(violations),
    }, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
