# SPDX-License-Identifier: MIT
"""Schedule diagnostics for engineering review.

Diagnostics recompute the physical traces behind a schedule:
balance residuals per slot, grid ramp steps, state of charge
excursions, and reserve coverage against the requirement.
Engineering uses these traces when a schedule surprises the
control room and the raw figures need a second look.
"""

from ls_constants import DT_HOURS, SLOTS, SOC_MAX, SOC_MIN
from ls_reserve import required_reserve_kw
from ls_storage import soc_trajectory

def balance_residuals(scenario, schedule):
    """Return supply minus demand for every slot."""
    residuals = []
    for t in range(SLOTS):
        supply = (
            schedule["grid_kw"][t] + schedule["pv_used_kw"][t]
            + schedule["discharge_kw"][t] + schedule["dr_kw"][t]
            + schedule["unserved_kw"][t])
        demand = (
            scenario["load_kw"][t] + scenario["ev_kw"][t]
            + schedule["charge_kw"][t])
        residuals.append(supply - demand)
    return residuals

def ramp_steps(schedule):
    """Return grid import changes between adjacent slots."""
    grid = schedule["grid_kw"]
    return [grid[t] - grid[t - 1] for t in range(1, SLOTS)]

def largest_ramp(schedule):
    """Return the slot and size of the largest grid ramp step."""
    steps = ramp_steps(schedule)
    index = max(range(len(steps)), key=lambda i: abs(steps[i]))
    return index + 1, steps[index]

def soc_excursions(schedule):
    """Return slots where state of charge leaves the band."""
    return [
        t for t in range(SLOTS)
        if schedule["soc"][t] < SOC_MIN or schedule["soc"][t] > SOC_MAX
    ]

def soc_trace_gap(schedule, config):
    """Return the largest gap between reported and recomputed soc."""
    path = soc_trajectory(schedule, config)
    return max(abs(path[t] - schedule["soc"][t]) for t in range(SLOTS))

def reserve_coverage(scenario, config, schedule):
    """Return held reserve minus the requirement per slot."""
    required = required_reserve_kw(scenario, config)
    island = set(scenario["island_slots"])
    return [
        0.0 if t in island else schedule["reserve_kw"][t] - required
        for t in range(SLOTS)
    ]

def diagnose_schedule(scenario, config, schedule):
    """Collect the headline diagnostic figures for one schedule."""
    residuals = balance_residuals(scenario, schedule)
    ramp_slot, ramp_kw = largest_ramp(schedule)
    coverage = reserve_coverage(scenario, config, schedule)
    return {
        "max_balance_residual_kw": round(max(abs(v) for v in residuals), 9),
        "largest_ramp_slot": ramp_slot,
        "largest_ramp_kw": round(ramp_kw, 6),
        "soc_excursion_slots": soc_excursions(schedule),
        "soc_trace_gap": round(soc_trace_gap(schedule, config), 9),
        "reserve_coverage_min_kw": round(min(coverage), 6),
        "grid_energy_kwh": round(sum(schedule["grid_kw"]) * DT_HOURS, 6),
    }
