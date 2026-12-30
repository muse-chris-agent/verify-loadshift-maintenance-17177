# SPDX-License-Identifier: MIT
"""Load and photovoltaic profile statistics.

Planning studies compare days through profile statistics: peak
and valley levels, load duration ordering, photovoltaic capacity
factor against the array nameplate, and the overlap between
solar output and building demand across the horizon.
"""

import math

from ls_constants import DT_HOURS, SLOTS

PV_NAMEPLATE_KW = 65.0

def profile_stats(values):
    """Return mean, peak, valley, and spread of a profile."""
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return {
        "mean_kw": round(mean, 6),
        "peak_kw": round(max(values), 6),
        "valley_kw": round(min(values), 6),
        "std_kw": round(math.sqrt(variance), 6),
        "energy_kwh": round(sum(values) * DT_HOURS, 6),
    }

def load_duration_curve(values):
    """Return profile levels sorted from largest to smallest."""
    return sorted(values, reverse=True)

def peak_window(values, width=16):
    """Return the start slot of the highest energy window."""
    best_start = 0
    best_total = None
    for start in range(0, SLOTS - width + 1):
        total = sum(values[start:start + width])
        if best_total is None or total > best_total:
            best_total = total
            best_start = start
    return best_start

def valley_slots(values, count=8):
    """Return the lowest demand slots in chronological order."""
    ranked = sorted(range(SLOTS), key=lambda t: (values[t], t))
    return sorted(ranked[:count])

def pv_capacity_factor(scenario):
    """Return solar energy against nameplate output for the day."""
    possible = PV_NAMEPLATE_KW * SLOTS * DT_HOURS
    return sum(scenario["pv_kw"]) * DT_HOURS / possible

def solar_self_supply_share(scenario):
    """Return solar energy as a share of building load energy."""
    load_energy = sum(scenario["load_kw"])
    if load_energy <= 0.0:
        return 0.0
    return sum(scenario["pv_kw"]) / load_energy

def profile_summary(scenario):
    """Summarize load and solar profiles for one scenario."""
    return {
        "load": profile_stats(scenario["load_kw"]),
        "pv": profile_stats(scenario["pv_kw"]),
        "load_peak_window_start": peak_window(scenario["load_kw"]),
        "pv_capacity_factor": round(pv_capacity_factor(scenario), 6),
        "solar_self_supply_share": round(
            solar_self_supply_share(scenario), 6),
    }
