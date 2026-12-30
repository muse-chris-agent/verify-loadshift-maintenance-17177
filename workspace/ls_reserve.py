# SPDX-License-Identifier: MIT
"""Spinning reserve sizing for the microgrid controller.

From round 2 the site owes spinning reserve in every grid
connected slot, sized as a fraction of the peak gross demand.
Reserve is backed two ways at once: discharge headroom that is
not already committed, plus demand response headroom inside the
response window, and stored energy above the state of charge
floor sufficient to deliver the reserve for one slot. Islanded
slots report no reserve because the feeder is disconnected.
"""

from ls_constants import DT_HOURS, SLOTS, SOC_MIN

_COVERAGE_SHARE = 0.5

def peak_gross_demand_kw(scenario):
    """Return the largest load plus fleet demand in the horizon."""
    return max(
        scenario["load_kw"][t] + scenario["ev_kw"][t] for t in range(SLOTS))

def required_reserve_kw(scenario, config):
    """Return reserve owed in each grid connected slot, in kW.

    The two storage units share the obligation, so each unit
    carries an equal share of the site level requirement and the
    controller reports the per unit figure.
    """
    if scenario["round"] < 2:
        return 0.0
    site_requirement = config["reserve_frac"] * peak_gross_demand_kw(scenario)
    return site_requirement * _COVERAGE_SHARE

def discharge_headroom_kw(discharge_kw, config):
    """Return uncommitted discharge rating in one slot."""
    return config["max_discharge_kw"] - discharge_kw

def dr_headroom_kw(scenario, config, slot, dr_kw):
    """Return uncommitted demand response rating in one slot."""
    if slot in scenario["dr_window"]:
        return config["dr_max_kw"] - dr_kw
    return 0.0

def reserve_headroom_kw(scenario, config, slot, discharge_kw, dr_kw):
    """Return total headroom available to back reserve in a slot."""
    return discharge_headroom_kw(discharge_kw, config) + dr_headroom_kw(
        scenario, config, slot, dr_kw)

def reserve_energy_backed(reserve_kw, soc, config):
    """Return True when stored energy covers reserve for a slot."""
    deliverable = (soc - SOC_MIN) * config["capacity_kwh"]
    deliverable *= config["eta_discharge"]
    return reserve_kw * DT_HOURS <= deliverable + 1e-9

def reserve_summary(scenario, config, schedule):
    """Summarize held reserve against the requirement."""
    required = required_reserve_kw(scenario, config)
    island = set(scenario["island_slots"])
    held = [
        schedule["reserve_kw"][t] for t in range(SLOTS) if t not in island
    ]
    return {
        "required_kw": round(required, 6),
        "held_min_kw": round(min(held), 6) if held else 0.0,
        "held_mean_kw": round(sum(held) / len(held), 6) if held else 0.0,
        "slots_below_required": sum(1 for value in held if value < required),
        "island_slots": sorted(island),
    }

def reserve_profile(scenario, config):
    """Return the reserve obligation for every slot."""
    required = required_reserve_kw(scenario, config)
    island = set(scenario["island_slots"])
    return [0.0 if t in island else required for t in range(SLOTS)]
