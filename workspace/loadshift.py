# SPDX-License-Identifier: MIT
"""Microgrid load shifting scheduler: starter skeleton.

This starter only wires the public interface. The scheduling logic is
naive: it serves net load from the grid, never charges or discharges
storage, never calls demand response, and holds no reserve. Replace
the bodies with a real implementation that satisfies instruction.md
across all four evolution rounds.
"""

import hashlib
import json
import math
import random

SLOTS = 96
DT_HOURS = 0.25
SOC_MIN = 0.10
SOC_MAX = 0.95
BALANCE_TOL = 1e-6
REASON_CODES = (
    "E_BALANCE", "E_SOC", "E_RAMP", "E_FEEDER",
    "E_RESERVE", "E_CARBON", "E_MIGRATION",
)

_TARIFF_V1 = (0.08, 0.16, 0.32)
_TARIFF_V3 = (0.07, 0.18, 0.38)


def tariff_table(version):
    """Return the 96 slot tariff in currency per kWh for a version."""
    if version == 1:
        off, shoulder, peak = _TARIFF_V1
        peak_slots = range(68, 84)
    elif version == 3:
        off, shoulder, peak = _TARIFF_V3
        peak_slots = range(64, 88)
    else:
        raise ValueError("E_MIGRATION: unknown tariff version %r" % (version,))
    table = []
    for slot in range(SLOTS):
        hour = slot // 4
        if slot in peak_slots:
            table.append(peak)
        elif 7 <= hour < 17 or 21 <= hour < 23:
            table.append(shoulder)
        else:
            table.append(off)
    return table


def default_config(version=3):
    """Return a fresh config dict at the requested schema version."""
    if version == 1:
        return {
            "version": 1,
            "capacity_kwh": 190.0,
            "max_charge_kw": 55.0,
            "max_discharge_kw": 55.0,
            "initial_soc": 0.50,
            "tariff_version": 1,
        }
    if version == 3:
        return {
            "version": 3,
            "capacity_kwh": 190.0,
            "max_charge_kw": 55.0,
            "max_discharge_kw": 55.0,
            "initial_soc": 0.50,
            "tariff_version": 3,
            "eta_charge": 0.95,
            "eta_discharge": 0.95,
            "ramp_kw_per_slot": 80.0,
            "reserve_frac": 0.10,
            "dr_max_kw": 20.0,
            "dr_price_per_kwh": 0.08,
            "demand_rate_per_kw": 0.35,
            "degradation_per_kwh": 0.01,
            "unserved_penalty_per_kwh": 2.50,
            "carbon_factor_kg_per_kwh": 0.55,
            "storage_units": 2,
            "fleet_ev_count": 40,
        }
    raise ValueError("E_MIGRATION: unknown config version %r" % (version,))


def migrate_config(config):
    """Starter stub: returns the config unchanged. Implement me."""
    return dict(config)


def generate_scenario(seed=7, round_no=4):
    """Build the deterministic synthetic scenario for one round."""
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


def required_reserve_kw(scenario, config):
    """Starter stub: no reserve. Implement me."""
    return 0.0


def validate_schedule(scenario, config, schedule):
    """Starter stub: accepts everything. Implement me."""
    return []


def settle(scenario, config, schedule):
    """Starter stub: energy cost only. Implement me."""
    tariff = tariff_table(scenario["tariff_version"])
    energy = sum(
        schedule["grid_kw"][t] * DT_HOURS * tariff[t] for t in range(SLOTS))
    return {
        "energy_cost": round(energy, 6),
        "dr_payment": 0.0,
        "degradation_cost": 0.0,
        "unserved_kwh": 0.0,
        "unserved_cost": 0.0,
        "peak_grid_kw": round(max(schedule["grid_kw"]), 6),
        "demand_charge": 0.0,
        "grid_kwh": round(sum(schedule["grid_kw"]) * DT_HOURS, 6),
        "carbon_kg": 0.0,
        "total_cost": round(energy, 6),
    }


def schedule_cost(scenario, config, schedule):
    return settle(scenario, config, schedule)["total_cost"]


def optimize(scenario, config=None):
    """Starter stub: grid serves net load, storage idle. Implement me."""
    grid = []
    pv_used = []
    for t in range(SLOTS):
        demand = scenario["load_kw"][t] + scenario["ev_kw"][t]
        used = min(scenario["pv_kw"][t], demand)
        pv_used.append(used)
        grid.append(demand - used)
    zeros = [0.0] * SLOTS
    return {
        "grid_kw": grid,
        "pv_used_kw": pv_used,
        "charge_kw": list(zeros),
        "discharge_kw": list(zeros),
        "dr_kw": list(zeros),
        "unserved_kw": list(zeros),
        "reserve_kw": list(zeros),
        "soc": [0.50] * SLOTS,
    }


def optimize_v1(scenario):
    """Round 1 entry point kept compatible for old callers."""
    return optimize(scenario)


def schedule_hash(schedule):
    """Stable hash over the rounded schedule values."""
    fields = (
        "grid_kw", "pv_used_kw", "charge_kw", "discharge_kw",
        "dr_kw", "unserved_kw", "reserve_kw", "soc",
    )
    payload = {
        field: [round(float(v), 9) for v in schedule[field]]
        for field in fields
    }
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def make_checkpoint(scenario, config, schedule, upto_slot):
    """Starter stub: prefix snapshot without drift checks."""
    fields = (
        "grid_kw", "pv_used_kw", "charge_kw", "discharge_kw",
        "dr_kw", "unserved_kw", "reserve_kw", "soc",
    )
    return {
        "seed": scenario["seed"],
        "round": scenario["round"],
        "upto_slot": upto_slot,
        "soc_at_checkpoint": schedule["soc"][upto_slot - 1],
        "prefix": {f: list(schedule[f][:upto_slot]) for f in fields},
        "prefix_hash": "",
        "full_hash": schedule_hash(schedule),
    }


def resume_schedule(checkpoint, scenario, config=None):
    """Starter stub: reruns optimize without checking the prefix."""
    return optimize(scenario, config)
