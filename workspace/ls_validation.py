# SPDX-License-Identifier: MIT
"""Schedule feasibility checks for operator review.

The checker recomputes power balance, storage band usage, and
feeder loading directly from a schedule dict. Findings carry one
of the fixed reason codes and the offending slot, with slot -1
for whole horizon findings. An empty list means the schedule
passed every check in this module.
"""

from ls_config import migrate_config
from ls_constants import BALANCE_TOL, SCHEDULE_FIELDS, SLOTS, SOC_MAX, SOC_MIN

def violation(code, slot, detail):
    """Build one violation record."""
    return {"code": code, "slot": slot, "detail": detail}

def _field_problems(schedule):
    problems = []
    for field in SCHEDULE_FIELDS:
        values = schedule.get(field) if isinstance(schedule, dict) else None
        if not isinstance(values, list) or len(values) != SLOTS:
            problems.append(violation(
                "E_BALANCE", -1, "field %s must hold 96 values" % field))
    return problems

def validate_schedule(scenario, config, schedule):
    """Check a schedule against the site operating rules."""
    config = migrate_config(config)
    violations = _field_problems(schedule)
    if violations:
        return violations
    for t in range(SLOTS):
        grid = schedule["grid_kw"][t]
        pv_used = schedule["pv_used_kw"][t]
        charge = schedule["charge_kw"][t]
        discharge = schedule["discharge_kw"][t]
        dr = schedule["dr_kw"][t]
        unserved = schedule["unserved_kw"][t]
        soc = schedule["soc"][t]
        supply = grid + pv_used + discharge + dr + unserved
        demand = scenario["load_kw"][t] + scenario["ev_kw"][t] + charge
        if abs(supply - demand) > BALANCE_TOL:
            violations.append(violation(
                "E_BALANCE", t, "supply minus demand %.9f" % (supply - demand)))
        if grid < -BALANCE_TOL or pv_used < -BALANCE_TOL:
            violations.append(violation("E_BALANCE", t, "negative supply"))
        if pv_used > scenario["pv_kw"][t] + 1e-9:
            violations.append(violation("E_BALANCE", t, "pv above forecast"))
        if charge > BALANCE_TOL and discharge > BALANCE_TOL:
            violations.append(violation(
                "E_SOC", t, "charge and discharge in the same slot"))
        if charge > config["max_charge_kw"] + 1e-9:
            violations.append(violation("E_SOC", t, "charge above rating"))
        if discharge > config["max_discharge_kw"] + 1e-9:
            violations.append(violation("E_SOC", t, "discharge above rating"))
        if soc < SOC_MIN - 1e-9 or soc > SOC_MAX + 1e-9:
            violations.append(violation(
                "E_SOC", t, "soc %.6f outside band" % soc))
        if grid > scenario["feeder_cap_kw"][t] + 1e-9:
            violations.append(violation(
                "E_FEEDER", t, "grid %.6f above feeder cap" % grid))
    return violations

def violation_counts(violations):
    """Count findings per reason code."""
    counts = {}
    for row in violations:
        counts[row["code"]] = counts.get(row["code"], 0) + 1
    return counts

def first_violation(violations, code=None):
    """Return the first finding, optionally filtered by code."""
    for row in violations:
        if code is None or row["code"] == code:
            return row
    return None

def is_feasible(scenario, config, schedule):
    """Return True when the checker finds nothing to report."""
    return not validate_schedule(scenario, config, schedule)

def describe_violations(violations, limit=10):
    """Render findings as plain operator lines."""
    lines = []
    for row in violations[:limit]:
        lines.append("slot %d %s %s" % (row["slot"], row["code"], row["detail"]))
    if len(violations) > limit:
        lines.append("and %d more findings" % (len(violations) - limit))
    return lines

def slots_with_code(violations, code):
    """Return sorted slots carrying one reason code."""
    return sorted(row["slot"] for row in violations if row["code"] == code)

def codes_present(violations):
    """Return the distinct reason codes in first seen order."""
    seen = []
    for row in violations:
        if row["code"] not in seen:
            seen.append(row["code"])
    return seen
