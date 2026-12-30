# SPDX-License-Identifier: MIT
"""Vehicle fleet charging load analysis.

The depot fleet of forty vehicles plugs in across the evening.
Charging demand tapers as vehicles finish, so the fleet profile
peaks at plug in time and eases toward midnight. Fleet load is
part of gross demand for reserve sizing and feeder loading, and
it is reported separately so transport can reconcile depot
energy against vehicle logs.
"""

from ls_constants import DT_HOURS, SLOTS

def fleet_energy_kwh(scenario):
    """Return total fleet charging energy in the horizon."""
    return sum(scenario["ev_kw"]) * DT_HOURS

def fleet_peak(scenario):
    """Return the slot and size of the largest fleet demand."""
    ev = scenario["ev_kw"]
    slot = max(range(SLOTS), key=lambda t: ev[t])
    return slot, ev[slot]

def per_vehicle_kw(scenario, slot):
    """Return mean charging power per vehicle in one slot."""
    count = scenario["fleet_ev_count"]
    if count <= 0:
        return 0.0
    return scenario["ev_kw"][slot] / count

def charging_slots(scenario):
    """Return slots where the fleet draws any power."""
    return [t for t in range(SLOTS) if scenario["ev_kw"][t] > 0.0]

def fleet_share_of_demand(scenario):
    """Return fleet energy as a share of gross demand energy."""
    gross = sum(
        scenario["load_kw"][t] + scenario["ev_kw"][t] for t in range(SLOTS))
    if gross <= 0.0:
        return 0.0
    return sum(scenario["ev_kw"]) / gross

def fleet_summary(scenario):
    """Summarize fleet size, energy, and peak for reports."""
    slot, peak = fleet_peak(scenario)
    slots = charging_slots(scenario)
    return {
        "fleet_ev_count": scenario["fleet_ev_count"],
        "energy_kwh": round(fleet_energy_kwh(scenario), 6),
        "peak_kw": round(peak, 6),
        "peak_slot": slot,
        "per_vehicle_peak_kw": round(per_vehicle_kw(scenario, slot), 6),
        "charging_slots": len(slots),
        "first_charging_slot": slots[0] if slots else None,
        "last_charging_slot": slots[-1] if slots else None,
        "share_of_demand": round(fleet_share_of_demand(scenario), 6),
    }
