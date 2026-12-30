# SPDX-License-Identifier: MIT
"""Carbon accounting for grid import.

Grid energy carries a fixed emission factor from the site
config. Round 4 added a daily cap on the resulting carbon
total, which couples the dispatch planner to the carbon ledger:
every imported kilowatt hour spends from the same budget
regardless of the tariff band it lands in.
"""

from ls_constants import DT_HOURS, SLOTS

def slot_carbon_kg(schedule, config):
    """Return carbon attributed to each slot of grid import."""
    factor = config["carbon_factor_kg_per_kwh"]
    return [schedule["grid_kw"][t] * DT_HOURS * factor for t in range(SLOTS)]

def total_carbon_kg(schedule, config):
    """Return total carbon for the horizon in kilograms."""
    return sum(slot_carbon_kg(schedule, config))

def remaining_budget_kg(scenario, config, schedule):
    """Return cap headroom, or None when the round has no cap."""
    cap = scenario.get("carbon_cap_kg")
    if cap is None:
        return None
    return cap - total_carbon_kg(schedule, config)

def budget_fraction_used(scenario, config, schedule):
    """Return the share of the carbon cap already spent."""
    cap = scenario.get("carbon_cap_kg")
    if not cap:
        return 0.0
    return total_carbon_kg(schedule, config) / cap

def carbon_intensity_band(scenario, config, schedule):
    """Classify cap usage into an operator band label."""
    if scenario.get("carbon_cap_kg") is None:
        return "uncapped"
    fraction = budget_fraction_used(scenario, config, schedule)
    if fraction <= 0.70:
        return "comfortable"
    if fraction <= 0.90:
        return "watch"
    if fraction <= 1.0:
        return "tight"
    return "over_cap"

def carbon_summary(scenario, config, schedule):
    """Summarize the carbon account for one schedule."""
    remaining = remaining_budget_kg(scenario, config, schedule)
    return {
        "carbon_kg": round(total_carbon_kg(schedule, config), 6),
        "carbon_cap_kg": scenario.get("carbon_cap_kg"),
        "remaining_kg": round(remaining, 6) if remaining is not None else None,
        "fraction_used": round(
            budget_fraction_used(scenario, config, schedule), 6),
        "band": carbon_intensity_band(scenario, config, schedule),
        "factor_kg_per_kwh": config["carbon_factor_kg_per_kwh"],
    }
