# SPDX-License-Identifier: MIT
"""Microgrid load shifting scheduler maintained across four rounds.

Round 1: peak shaving and storage arbitrage under time of use
tariffs. Round 2: demand response windows and spinning reserve,
with reserve never double counted against committed discharge.
Round 3: tariff table v3, a derated feeder, fleet EV load, and
config migration from v1 to v3. Round 4: a carbon cap and
islanded slots that must still serve load, with the round 1
entry point kept compatible.

The package splits along operational lines. Tariff calendars,
config schemas, scenario generation, the storage model, reserve
sizing, feasibility checks, the settlement ledger, dispatch
planning, and schedule snapshots each live in their own module.
This facade re-exports the public interface so callers import
one module. All data is generated from fixed seeds and every
figure is recomputed from the schedule itself.
"""

import os as _os
import sys as _sys

_HERE = _os.path.dirname(_os.path.abspath(__file__))
if _HERE not in _sys.path:
    _sys.path.insert(0, _HERE)

from ls_checkpoint import make_checkpoint, resume_schedule, schedule_hash
from ls_config import default_config, migrate_config
from ls_constants import (
    BALANCE_TOL, DT_HOURS, REASON_CODES, SCHEDULE_FIELDS, SLOTS,
    SOC_MAX, SOC_MIN,
)
from ls_optimizer import optimize, optimize_v1
from ls_reporting import summarize_schedule
from ls_reserve import required_reserve_kw
from ls_scenario import generate_scenario
from ls_settlement import schedule_cost, settle
from ls_tariff import tariff_table
from ls_validation import validate_schedule

__all__ = [
    "SLOTS", "DT_HOURS", "SOC_MIN", "SOC_MAX", "BALANCE_TOL",
    "REASON_CODES", "SCHEDULE_FIELDS", "tariff_table",
    "default_config", "migrate_config", "generate_scenario",
    "required_reserve_kw", "validate_schedule", "settle",
    "schedule_cost", "optimize", "optimize_v1", "schedule_hash",
    "make_checkpoint", "resume_schedule", "summarize_schedule",
]
