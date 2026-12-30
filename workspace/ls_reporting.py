# SPDX-License-Identifier: MIT
"""Operator reporting over finished schedules.

Reports roll the 96 slot horizon up to hourly figures, render a
plain text slot table for the control room log, and summarize
where grid import, storage cycling, and reserve holding landed
during the day. Everything here reads a schedule dict and never
changes it.
"""

from ls_constants import DT_HOURS, SCHEDULE_FIELDS, SLOTS, slot_label

def hourly_rollup(schedule, field):
    """Return hourly energy or mean state of charge for a field."""
    values = schedule[field]
    hours = []
    for hour in range(24):
        window = values[hour * 4:(hour + 1) * 4]
        if field == "soc":
            hours.append(round(sum(window) / len(window), 6))
        else:
            hours.append(round(sum(window) * DT_HOURS, 6))
    return hours

def field_totals(schedule):
    """Return horizon totals for every schedule field."""
    totals = {}
    for field in SCHEDULE_FIELDS:
        if field == "soc":
            totals[field] = round(schedule[field][-1], 6)
        else:
            totals[field] = round(sum(schedule[field]) * DT_HOURS, 6)
    return totals

def summarize_schedule(scenario, schedule):
    """Summarize one schedule against its scenario."""
    grid = schedule["grid_kw"]
    peak_slot = max(range(SLOTS), key=lambda t: grid[t])
    return {
        "seed": scenario["seed"],
        "round": scenario["round"],
        "grid_kwh": round(sum(grid) * DT_HOURS, 6),
        "peak_grid_kw": round(grid[peak_slot], 6),
        "peak_grid_slot": peak_slot,
        "peak_grid_time": slot_label(peak_slot),
        "pv_used_kwh": round(sum(schedule["pv_used_kw"]) * DT_HOURS, 6),
        "charge_kwh": round(sum(schedule["charge_kw"]) * DT_HOURS, 6),
        "discharge_kwh": round(sum(schedule["discharge_kw"]) * DT_HOURS, 6),
        "dr_kwh": round(sum(schedule["dr_kw"]) * DT_HOURS, 6),
        "unserved_kwh": round(sum(schedule["unserved_kw"]) * DT_HOURS, 6),
        "soc_end": round(schedule["soc"][-1], 6),
    }

def render_slot_table(schedule, first=0, last=SLOTS):
    """Render schedule rows as fixed width operator text."""
    header = "slot time  grid    pv    charge discharge dr    unserved reserve soc"
    lines = [header]
    for t in range(first, last):
        lines.append(
            "%4d %s %7.2f %6.2f %7.2f %9.2f %5.2f %8.2f %7.2f %.3f" % (
                t, slot_label(t), schedule["grid_kw"][t],
                schedule["pv_used_kw"][t], schedule["charge_kw"][t],
                schedule["discharge_kw"][t], schedule["dr_kw"][t],
                schedule["unserved_kw"][t], schedule["reserve_kw"][t],
                schedule["soc"][t]))
    return lines

def busiest_hours(schedule, count=3):
    """Return the hours with the largest grid import energy."""
    hourly = hourly_rollup(schedule, "grid_kw")
    ranked = sorted(range(24), key=lambda hour: (-hourly[hour], hour))
    return [(hour, hourly[hour]) for hour in sorted(ranked[:count])]
