# SPDX-License-Identifier: MIT
"""Storage plant model for the two aggregated battery units.

The site controller treats the pair of units as one capacity with
one charge rating and one discharge rating. Charging stores
eta_charge of the drawn energy. Discharging draws the delivered
energy divided by eta_discharge out of the cells. State of charge
is tracked as a fraction of nameplate capacity at the end of each
slot.
"""

from ls_constants import DT_HOURS, SLOTS, SOC_MAX, SOC_MIN

def soc_after(soc, charge_kw, discharge_kw, config):
    """Return state of charge after one slot of storage power."""
    stored = charge_kw * config["eta_charge"]
    drawn = discharge_kw / config["eta_discharge"]
    delta = (stored - drawn) * DT_HOURS / config["capacity_kwh"]
    return soc + delta

def soc_trajectory(schedule, config):
    """Recompute the state of charge path implied by a schedule."""
    soc = config["initial_soc"]
    path = []
    for t in range(SLOTS):
        soc = soc_after(
            soc, schedule["charge_kw"][t], schedule["discharge_kw"][t], config)
        path.append(soc)
    return path

def usable_energy_kwh(config):
    """Return energy between the operating band limits."""
    return (SOC_MAX - SOC_MIN) * config["capacity_kwh"]

def energy_above_floor_kwh(soc, config):
    """Return deliverable energy held above the band floor."""
    held = max(0.0, soc - SOC_MIN) * config["capacity_kwh"]
    return held * config["eta_discharge"]

def room_below_ceiling_kwh(soc, config):
    """Return drawn energy that still fits below the band ceiling."""
    room = max(0.0, SOC_MAX - soc) * config["capacity_kwh"]
    return room / config["eta_charge"]

def charge_power_for_soc_gain(gain, config):
    """Return charge power that lifts state of charge by a gain."""
    return gain * config["capacity_kwh"] / (DT_HOURS * config["eta_charge"])

def discharge_power_for_soc_drop(drop, config):
    """Return discharge power that lowers state of charge by a drop."""
    return drop * config["capacity_kwh"] * config["eta_discharge"] / DT_HOURS

def throughput_kwh(schedule):
    """Return charge plus discharge energy across the horizon."""
    total = sum(schedule["charge_kw"]) + sum(schedule["discharge_kw"])
    return total * DT_HOURS

def equivalent_cycles(schedule, config):
    """Return throughput expressed as full capacity cycles."""
    return throughput_kwh(schedule) / (2.0 * config["capacity_kwh"])

def idle_slots(schedule):
    """Return slots where storage neither charges nor discharges."""
    return [
        t for t in range(SLOTS)
        if schedule["charge_kw"][t] <= 0.0 and schedule["discharge_kw"][t] <= 0.0
    ]

def storage_summary(schedule, config):
    """Summarize cycling, band usage, and end state of charge."""
    soc = schedule["soc"]
    return {
        "throughput_kwh": round(throughput_kwh(schedule), 6),
        "equivalent_cycles": round(equivalent_cycles(schedule, config), 6),
        "charge_kwh": round(sum(schedule["charge_kw"]) * DT_HOURS, 6),
        "discharge_kwh": round(sum(schedule["discharge_kw"]) * DT_HOURS, 6),
        "soc_min": round(min(soc), 6),
        "soc_max": round(max(soc), 6),
        "soc_end": round(soc[-1], 6),
        "idle_slots": len(idle_slots(schedule)),
        "usable_energy_kwh": round(usable_energy_kwh(config), 6),
    }
