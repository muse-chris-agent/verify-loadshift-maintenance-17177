# SPDX-License-Identifier: MIT
"""Dispatch planning for the microgrid controller.

The planner builds one schedule per scenario. Photovoltaic
output is taken on site first, the feeder covers the remaining
net demand, and storage is held at its starting state of charge
so the plant keeps a full reserve margin for unplanned events.
Demand response is left to the aggregator desk. The round 1
entry point shares this planner so older callers keep working
on newer scenarios.
"""

from ls_config import default_config, migrate_config
from ls_constants import SLOTS, empty_schedule
from ls_reserve import required_reserve_kw

def net_demand_kw(scenario, slot):
    """Return demand after photovoltaic output in one slot."""
    demand = scenario["load_kw"][slot] + scenario["ev_kw"][slot]
    return demand - min(scenario["pv_kw"][slot], demand)

def pv_taken_kw(scenario, slot):
    """Return photovoltaic output taken on site in one slot."""
    demand = scenario["load_kw"][slot] + scenario["ev_kw"][slot]
    return min(scenario["pv_kw"][slot], demand)

def baseline_schedule(scenario, config):
    """Build the feeder led schedule used for daily planning."""
    schedule = empty_schedule(config["initial_soc"])
    reserve = required_reserve_kw(scenario, config)
    island = set(scenario["island_slots"])
    for t in range(SLOTS):
        schedule["pv_used_kw"][t] = pv_taken_kw(scenario, t)
        schedule["grid_kw"][t] = net_demand_kw(scenario, t)
        schedule["reserve_kw"][t] = 0.0 if t in island else reserve
    return schedule

def optimize(scenario, config=None):
    """Return a dispatch schedule for one scenario."""
    config = migrate_config(config if config is not None else default_config(3))
    return baseline_schedule(scenario, config)

def optimize_v1(scenario):
    """Round 1 entry point kept compatible for old callers."""
    config = migrate_config(default_config(1))
    config["tariff_version"] = scenario["tariff_version"]
    return optimize(scenario, config)

def planning_notes(scenario, config=None):
    """Summarize the planner inputs for the operator log."""
    config = migrate_config(config if config is not None else default_config(3))
    schedule = baseline_schedule(scenario, config)
    return {
        "round": scenario["round"],
        "peak_grid_kw": round(max(schedule["grid_kw"]), 6),
        "reserve_kw": round(required_reserve_kw(scenario, config), 6),
        "storage_units": config["storage_units"],
        "fleet_ev_count": scenario["fleet_ev_count"],
        "island_slots": list(scenario["island_slots"]),
    }

def demand_window_summary(scenario):
    """Summarize demand across the response and island windows."""
    def window_peak(slots):
        if not slots:
            return 0.0
        return max(
            scenario["load_kw"][t] + scenario["ev_kw"][t] for t in slots)
    return {
        "dr_window_peak_kw": round(window_peak(scenario["dr_window"]), 6),
        "island_peak_kw": round(window_peak(scenario["island_slots"]), 6),
        "evening_peak_kw": round(window_peak(list(range(64, 88))), 6),
        "overnight_valley_kw": round(min(
            scenario["load_kw"][t] for t in range(0, 24)), 6),
    }

def grid_import_profile(scenario, config=None):
    """Return the planned grid import profile for one scenario."""
    return list(optimize(scenario, config)["grid_kw"])
