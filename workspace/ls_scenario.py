# SPDX-License-Identifier: MIT
"""Deterministic scenario generation for planning studies.

A scenario layers four rounds of site history onto one base day.
Round 1 is the original plant: building load, a photovoltaic
array, tariff version 1, and a 200 kW feeder. Round 2 added the
demand response window. Round 3 brought tariff version 3, the
evening feeder derating, and the vehicle fleet. Round 4 added
islanded slots and the daily carbon cap. Base profiles come from
the seed alone so rounds stay comparable against each other.
"""

import math
import random

from ls_constants import DT_HOURS, SLOTS

def generate_scenario(seed=7, round_no=4):
    """Build the deterministic scenario dict for one round."""
    if round_no not in (1, 2, 3, 4):
        raise ValueError("round_no must be 1..4")
    rng = random.Random(seed * 1000 + round_no)
    base_rng = random.Random(seed)
    load = []
    pv = []
    for slot in range(SLOTS):
        hour = slot / 4.0
        morning = 30.0 * math.exp(-((hour - 8.5) ** 2) / 6.0)
        evening = 52.0 * math.exp(-((hour - 19.0) ** 2) / 5.0)
        level = 74.0 + morning + evening + base_rng.uniform(-4.0, 4.0)
        load.append(round(level, 6))
        solar = 58.0 * math.exp(-((hour - 12.5) ** 2) / 7.0)
        pv.append(round(max(0.0, solar + base_rng.uniform(-2.0, 2.0)), 6))
    ev = [0.0] * SLOTS
    if round_no >= 3:
        for slot in range(68, 92):
            taper = 1.0 - 0.5 * (slot - 68) / 24.0
            ev[slot] = round(24.0 * taper + rng.uniform(-1.0, 1.0), 6)
    feeder = [200.0] * SLOTS
    if round_no >= 3:
        for slot in range(64, 88):
            feeder[slot] = 128.0
    island = list(range(60, 64)) if round_no >= 4 else []
    return {
        "seed": seed,
        "round": round_no,
        "slots": SLOTS,
        "load_kw": load,
        "pv_kw": pv,
        "ev_kw": ev,
        "feeder_cap_kw": feeder,
        "dr_window": list(range(68, 84)) if round_no >= 2 else [],
        "island_slots": island,
        "carbon_cap_kg": 1000.0 if round_no >= 4 else None,
        "tariff_version": 3 if round_no >= 3 else 1,
        "storage_units": 2,
        "fleet_ev_count": 40 if round_no >= 3 else 0,
    }

def net_load_profile(scenario):
    """Return load plus fleet demand minus photovoltaic output."""
    return [
        scenario["load_kw"][t] + scenario["ev_kw"][t] - scenario["pv_kw"][t]
        for t in range(SLOTS)
    ]

def gross_demand_profile(scenario):
    """Return building load plus fleet demand per slot."""
    return [
        scenario["load_kw"][t] + scenario["ev_kw"][t] for t in range(SLOTS)
    ]

def peak_demand(scenario):
    """Return the slot and size of the largest gross demand."""
    demand = gross_demand_profile(scenario)
    slot = max(range(SLOTS), key=lambda t: demand[t])
    return slot, demand[slot]

def round_features(round_no):
    """Describe which site features one round carries."""
    return {
        "round": round_no,
        "demand_response": round_no >= 2,
        "fleet_ev": round_no >= 3,
        "feeder_derating": round_no >= 3,
        "tariff_version": 3 if round_no >= 3 else 1,
        "islanding": round_no >= 4,
        "carbon_cap": round_no >= 4,
    }

def scenario_summary(scenario):
    """Summarize energies and peaks for operator reports."""
    slot, peak = peak_demand(scenario)
    return {
        "seed": scenario["seed"],
        "round": scenario["round"],
        "load_kwh": round(sum(scenario["load_kw"]) * DT_HOURS, 6),
        "pv_kwh": round(sum(scenario["pv_kw"]) * DT_HOURS, 6),
        "ev_kwh": round(sum(scenario["ev_kw"]) * DT_HOURS, 6),
        "peak_demand_kw": round(peak, 6),
        "peak_demand_slot": slot,
        "feeder_min_kw": min(scenario["feeder_cap_kw"]),
        "dr_slots": len(scenario["dr_window"]),
        "island_slots": list(scenario["island_slots"]),
        "carbon_cap_kg": scenario["carbon_cap_kg"],
    }
