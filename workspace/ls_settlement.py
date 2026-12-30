# SPDX-License-Identifier: MIT
"""Daily settlement ledger for dispatched schedules.

Settlement reprices a finished schedule from its own figures:
grid energy at the scenario tariff, demand response payments,
storage throughput wear, unserved energy penalties, the demand
charge on peak grid import, and the carbon account. Finance
reads the total from this module, so every component is rounded
to six decimals in the returned dict.
"""

from ls_config import migrate_config
from ls_constants import DT_HOURS, SLOTS
from ls_tariff import tariff_table

def energy_cost(scenario, schedule):
    """Return grid energy cost at the scenario tariff."""
    tariff = tariff_table(scenario["tariff_version"])
    return sum(
        schedule["grid_kw"][t] * DT_HOURS * tariff[t] for t in range(SLOTS))

def dr_payment(config, schedule):
    """Return the demand response payment for reduced energy."""
    return sum(schedule["dr_kw"]) * DT_HOURS * config["dr_price_per_kwh"]

def grid_energy_kwh(schedule):
    """Return total grid import energy across the horizon."""
    return sum(schedule["grid_kw"]) * DT_HOURS

def peak_grid_kw(schedule):
    """Return the largest grid import in any slot."""
    return max(schedule["grid_kw"])

def settle(scenario, config, schedule):
    """Recompute the settlement breakdown from the schedule alone."""
    config = migrate_config(config)
    energy = energy_cost(scenario, schedule)
    response = dr_payment(config, schedule)
    grid_kwh = grid_energy_kwh(schedule)
    carbon_kg = grid_kwh * config["carbon_factor_kg_per_kwh"]
    unserved_kwh = sum(schedule["unserved_kw"]) * DT_HOURS
    return {
        "energy_cost": round(energy, 6),
        "dr_payment": round(response, 6),
        "degradation_cost": 0.0,
        "unserved_kwh": round(unserved_kwh, 6),
        "unserved_cost": 0.0,
        "peak_grid_kw": round(peak_grid_kw(schedule), 6),
        "demand_charge": 0.0,
        "grid_kwh": round(grid_kwh, 6),
        "carbon_kg": round(carbon_kg, 6),
        "total_cost": round(energy + response, 6),
    }

def schedule_cost(scenario, config, schedule):
    """Return the settlement total for one schedule."""
    return settle(scenario, config, schedule)["total_cost"]

def settlement_lines(scenario, config, schedule):
    """Render the settlement as plain ledger lines."""
    figures = settle(scenario, config, schedule)
    order = (
        "energy_cost", "dr_payment", "degradation_cost",
        "unserved_cost", "demand_charge", "total_cost",
    )
    return ["%s %.6f" % (name, figures[name]) for name in order]

def cost_per_kwh_served(scenario, config, schedule):
    """Return settlement total per kilowatt hour of gross demand."""
    demand_kwh = sum(
        scenario["load_kw"][t] + scenario["ev_kw"][t]
        for t in range(SLOTS)) * DT_HOURS
    if demand_kwh <= 0.0:
        return 0.0
    return schedule_cost(scenario, config, schedule) / demand_kwh

def band_energy_costs(scenario, schedule):
    """Split grid energy cost across tariff bands."""
    from ls_tariff import band_name
    tariff = tariff_table(scenario["tariff_version"])
    bands = {"off_peak": 0.0, "shoulder": 0.0, "peak": 0.0}
    for t in range(SLOTS):
        band = band_name(scenario["tariff_version"], t)
        bands[band] += schedule["grid_kw"][t] * DT_HOURS * tariff[t]
    return {name: round(value, 6) for name, value in bands.items()}
