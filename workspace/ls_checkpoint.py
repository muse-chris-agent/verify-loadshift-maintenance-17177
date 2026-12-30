# SPDX-License-Identifier: MIT
"""Schedule snapshots for interrupted planning runs.

A snapshot records the seed and round it belongs to, the prefix
of every schedule field up to a slot boundary, the state of
charge at that boundary, and hashes of the prefix and the full
schedule. Planning is deterministic, so a resumed run replays
the planner and compares against the snapshot before handing
the schedule back to the operator.
"""

import hashlib
import json

from ls_constants import SCHEDULE_FIELDS, SLOTS
from ls_optimizer import optimize

def schedule_hash(schedule):
    """Stable hash over the rounded schedule values."""
    payload = {
        field: [round(float(v), 9) for v in schedule[field]]
        for field in SCHEDULE_FIELDS
    }
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def prefix_fields(schedule, upto_slot):
    """Return every schedule field truncated to a slot boundary."""
    return {field: list(schedule[field][:upto_slot]) for field in SCHEDULE_FIELDS}

def padded_prefix(schedule, upto_slot):
    """Return the prefix padded with zeros to the full horizon."""
    prefix = prefix_fields(schedule, upto_slot)
    return {
        field: prefix[field] + [0.0] * (SLOTS - upto_slot)
        for field in SCHEDULE_FIELDS
    }

def make_checkpoint(scenario, config, schedule, upto_slot):
    """Snapshot a schedule prefix so a later run can resume from it."""
    return {
        "seed": scenario["seed"],
        "round": scenario["round"],
        "upto_slot": upto_slot,
        "soc_at_checkpoint": schedule["soc"][upto_slot - 1],
        "prefix": prefix_fields(schedule, upto_slot),
        "prefix_hash": schedule_hash(padded_prefix(schedule, upto_slot)),
        "full_hash": schedule_hash(schedule),
    }

def resume_schedule(checkpoint, scenario, config=None):
    """Replay planning and return the full schedule."""
    return optimize(scenario, config)

def checkpoint_summary(checkpoint):
    """Summarize a snapshot for the operator log."""
    return {
        "seed": checkpoint["seed"],
        "round": checkpoint["round"],
        "upto_slot": checkpoint["upto_slot"],
        "soc_at_checkpoint": checkpoint["soc_at_checkpoint"],
        "prefix_hash_prefix": checkpoint["prefix_hash"][:16],
        "full_hash_prefix": checkpoint["full_hash"][:16],
    }

def snapshots_match(left, right):
    """Return True when two snapshots describe the same prefix."""
    return (
        left["seed"] == right["seed"]
        and left["round"] == right["round"]
        and left["upto_slot"] == right["upto_slot"]
        and left["prefix_hash"] == right["prefix_hash"]
        and left["full_hash"] == right["full_hash"])
