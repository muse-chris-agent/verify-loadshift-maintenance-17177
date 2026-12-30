# SPDX-License-Identifier: MIT
"""Time of use tariff calendars for the dispatch package.

Two tariff versions are in service. Version 1 prices the evening
peak in slots 68 to 83. Version 3 repriced every band and widened
the peak window to slots 64 to 87 after the feeder derating study.
Shoulder hours run 07:00 to 17:00 and 21:00 to 23:00 outside the
peak window. Remaining slots are off peak. Prices are currency per
kilowatt hour.
"""

from ls_constants import DT_HOURS, SLOTS

_TARIFF_V1 = (0.08, 0.16, 0.32)
_TARIFF_V3 = (0.07, 0.18, 0.38)
_BAND_NAMES = ("off_peak", "shoulder", "peak")

def _bands(version):
    if version == 1:
        return _TARIFF_V1, range(68, 84)
    if version == 3:
        return _TARIFF_V3, range(64, 88)
    raise ValueError("E_MIGRATION: unknown tariff version %r" % (version,))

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

def band_name(version, slot):
    """Return the tariff band name covering one slot."""
    prices, peak_slots = _bands(version)
    if slot in peak_slots:
        return "peak"
    hour = slot // 4
    if 7 <= hour < 17 or 21 <= hour < 23:
        return "shoulder"
    return "off_peak"

def band_slots(version, band):
    """Return every slot priced in one named band."""
    return [slot for slot in range(SLOTS) if band_name(version, slot) == band]

def band_price(version, band):
    """Return the per kWh price of one named band."""
    prices, _peak = _bands(version)
    return prices[_BAND_NAMES.index(band)]

def price_at(version, slot):
    """Return the tariff price in one slot."""
    return tariff_table(version)[slot]

def average_price(version):
    """Return the unweighted mean price across the horizon."""
    table = tariff_table(version)
    return sum(table) / len(table)

def cheapest_slots(version, count):
    """Return the count cheapest slots in chronological order."""
    table = tariff_table(version)
    ranked = sorted(range(SLOTS), key=lambda slot: (table[slot], slot))
    return sorted(ranked[:count])

def dearest_slots(version, count):
    """Return the count most expensive slots in chronological order."""
    table = tariff_table(version)
    ranked = sorted(range(SLOTS), key=lambda slot: (-table[slot], slot))
    return sorted(ranked[:count])

def weighted_price(power_kw, version):
    """Return the energy weighted average price of a power profile."""
    table = tariff_table(version)
    energy = sum(power_kw) * DT_HOURS
    if energy <= 0.0:
        return 0.0
    cost = sum(power_kw[t] * DT_HOURS * table[t] for t in range(SLOTS))
    return cost / energy

def tariff_summary(version):
    """Summarize band sizes, prices, and the daily mean price."""
    summary = {"version": version, "average_price": round(average_price(version), 6)}
    for band in _BAND_NAMES:
        slots = band_slots(version, band)
        summary[band] = {
            "price_per_kwh": band_price(version, band),
            "slots": len(slots),
            "first_slot": slots[0] if slots else None,
            "last_slot": slots[-1] if slots else None,
        }
    return summary
