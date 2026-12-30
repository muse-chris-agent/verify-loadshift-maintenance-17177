# SPDX-License-Identifier: MIT
"""Feeder capacity and loading analysis.

The site feeder is rated at 200 kW. Since round 3 the network
operator derates it to 128 kW across the evening window while
upstream works continue. Loading analysis compares scheduled
grid import against the cap in force for each slot and flags
the tightest slots for the control room.
"""

from ls_constants import SLOTS

def derated_slots(scenario):
    """Return slots where the feeder cap sits below its rating."""
    rating = max(scenario["feeder_cap_kw"])
    return [t for t in range(SLOTS) if scenario["feeder_cap_kw"][t] < rating]

def headroom_profile(scenario, schedule):
    """Return unused feeder capacity per slot in kW."""
    return [
        scenario["feeder_cap_kw"][t] - schedule["grid_kw"][t]
        for t in range(SLOTS)
    ]

def loading_ratios(scenario, schedule):
    """Return grid import as a fraction of the cap per slot."""
    return [
        schedule["grid_kw"][t] / scenario["feeder_cap_kw"][t]
        if scenario["feeder_cap_kw"][t] > 0.0 else 0.0
        for t in range(SLOTS)
    ]

def tightest_slots(scenario, schedule, count=5):
    """Return the slots with the least feeder headroom."""
    headroom = headroom_profile(scenario, schedule)
    ranked = sorted(range(SLOTS), key=lambda t: (headroom[t], t))
    return [(t, round(headroom[t], 6)) for t in ranked[:count]]

def feeder_summary(scenario, schedule):
    """Summarize feeder rating, derating, and peak loading."""
    ratios = loading_ratios(scenario, schedule)
    peak_slot = max(range(SLOTS), key=lambda t: ratios[t])
    return {
        "rating_kw": max(scenario["feeder_cap_kw"]),
        "minimum_cap_kw": min(scenario["feeder_cap_kw"]),
        "derated_slots": derated_slots(scenario),
        "peak_loading_ratio": round(ratios[peak_slot], 6),
        "peak_loading_slot": peak_slot,
        "minimum_headroom_kw": round(
            min(headroom_profile(scenario, schedule)), 6),
    }
