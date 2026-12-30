# SPDX-License-Identifier: MIT
"""Shared constants for the microgrid dispatch package.

Every module in the package reads slot counts, state of charge
limits, and tolerance values from here so the tariff calendar, the
storage model, and the settlement ledger agree on units. A slot is
one quarter hour. Power values are kilowatts, energy values are
kilowatt hours, and state of charge is a fraction of nameplate
capacity.
"""

SLOTS = 96
DT_HOURS = 0.25
SLOT_MINUTES = 15
HORIZON_HOURS = 24
SOC_MIN = 0.10
SOC_MAX = 0.95
BALANCE_TOL = 1e-6
SOC_TOL = 1e-6
POWER_TOL = 1e-9
REASON_CODES = (
    "E_BALANCE", "E_SOC", "E_RAMP", "E_FEEDER",
    "E_RESERVE", "E_CARBON", "E_MIGRATION",
)
SCHEDULE_FIELDS = (
    "grid_kw", "pv_used_kw", "charge_kw", "discharge_kw",
    "dr_kw", "unserved_kw", "reserve_kw", "soc",
)
FIELD_UNITS = {
    "grid_kw": "kW imported from the feeder",
    "pv_used_kw": "kW of photovoltaic output taken on site",
    "charge_kw": "kW drawn into storage",
    "discharge_kw": "kW delivered from storage",
    "dr_kw": "kW of demand response reduction",
    "unserved_kw": "kW of load not served",
    "reserve_kw": "kW of spinning reserve held",
    "soc": "fraction of storage capacity",
}
POWER_FIELDS = SCHEDULE_FIELDS[:7]

def slot_hour(slot):
    """Return the fractional hour of day at the start of a slot."""
    return slot * DT_HOURS

def slot_label(slot):
    """Return an HH:MM label for the start of a slot."""
    minutes = slot * SLOT_MINUTES
    return "%02d:%02d" % (minutes // 60, minutes % 60)

def clamp_soc(value):
    """Clamp a state of charge fraction into the operating band."""
    return min(SOC_MAX, max(SOC_MIN, value))

def soc_in_band(value):
    """Return True when a state of charge sits inside the band."""
    return SOC_MIN - POWER_TOL <= value <= SOC_MAX + POWER_TOL

def energy_kwh(power_kw, slots=1):
    """Convert a steady power level over some slots to energy."""
    return power_kw * DT_HOURS * slots

def mean_power(values):
    """Return the mean of a power profile, or zero when empty."""
    return sum(values) / len(values) if values else 0.0

def profile_energy_kwh(values):
    """Return total energy under a per slot power profile."""
    return sum(values) * DT_HOURS

def empty_schedule(initial_soc):
    """Return a schedule dict of zero power and flat state of charge."""
    schedule = {field: [0.0] * SLOTS for field in POWER_FIELDS}
    schedule["soc"] = [float(initial_soc)] * SLOTS
    return schedule

def copy_schedule(schedule):
    """Return a deep copy of the eight schedule fields."""
    return {field: list(schedule[field]) for field in SCHEDULE_FIELDS}
