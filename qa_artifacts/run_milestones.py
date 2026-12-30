#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Milestone and checkpoint replay.

Validates that milestones/DAG.json is acyclic over M1 to M4, that
milestones/trace.jsonl carries timestamp, wait_ms, input_tokens,
output_tokens, and milestone_id on every line, and that each
checkpoint scenario recomputed against the reference implementation
in an isolated copy matches checkpoints/mN/expected.json exactly.
The M3 checkpoint also replays the alternative implementation and
records the cost gap between the two solvers. Writes
qa_artifacts/milestones_report.json.
"""

import importlib.util
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _apply_patch(patch_name, tmp):
    # Pure Python unified diff applier: python:3.12-slim has no
    # external patch or git binary.
    spec = importlib.util.spec_from_file_location(
        "apply_patch", os.path.join(ROOT, "solution", "apply_patch.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.apply_patch(os.path.join(tmp, "solution", patch_name), root=tmp)


def load_solver(patch_name, label):
    tmp = tempfile.mkdtemp(prefix="loadshift-milestones-")
    for name in ("workspace", "solution"):
        shutil.copytree(os.path.join(ROOT, name), os.path.join(tmp, name),
                        ignore=shutil.ignore_patterns("__pycache__"))
    _apply_patch(patch_name, tmp)
    workspace = os.path.join(tmp, "workspace")
    if workspace not in sys.path:
        sys.path.insert(0, workspace)
    path = os.path.join(workspace, "loadshift.py")
    spec = importlib.util.spec_from_file_location(label, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, tmp


def check_dag():
    with open(os.path.join(ROOT, "milestones", "DAG.json")) as handle:
        dag = json.load(handle)
    nodes = {row["id"]: row for row in dag["milestones"]}
    problems = []
    if sorted(nodes) != ["M1", "M2", "M3", "M4"]:
        problems.append("milestone ids are not M1 to M4")
    state = {}

    def visit(node_id, trail):
        if state.get(node_id) == "done":
            return
        if state.get(node_id) == "open":
            problems.append("cycle through " + node_id)
            return
        state[node_id] = "open"
        for dep in nodes[node_id]["depends_on"]:
            if dep not in nodes:
                problems.append("unknown dependency " + dep)
            else:
                visit(dep, trail + [node_id])
        state[node_id] = "done"

    for node_id in sorted(nodes):
        visit(node_id, [])
        checkpoint = os.path.join(ROOT, nodes[node_id]["checkpoint"],
                                  "expected.json")
        if not os.path.exists(checkpoint):
            problems.append("missing checkpoint for " + node_id)
    return dag, problems


def check_trace():
    path = os.path.join(ROOT, "milestones", "trace.jsonl")
    rows = []
    problems = []
    required = ["timestamp", "wait_ms", "input_tokens",
                "output_tokens", "milestone_id"]
    with open(path) as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            rows.append(row)
            for field in required:
                if field not in row:
                    problems.append("trace line %d lacks %s" % (number, field))
            wait = row.get("wait_ms")
            if not isinstance(wait, (int, float)) or isinstance(wait, bool) or wait <= 0:
                problems.append("trace line %d wait_ms not a positive number" % number)
            for field in ("input_tokens", "output_tokens"):
                value = row.get(field)
                if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                    problems.append(
                        "trace line %d %s not a non-negative integer" % (number, field))
            if not isinstance(row.get("timestamp"), str) or not row.get("timestamp"):
                problems.append("trace line %d timestamp missing" % number)
            if not isinstance(row.get("milestone_id"), str) or not row.get("milestone_id"):
                problems.append("trace line %d milestone_id missing" % number)
    seen = sorted(row["milestone_id"] for row in rows)
    if seen != ["M1", "M2", "M3", "M4"]:
        problems.append("trace does not cover M1 to M4 exactly")
    return rows, problems


def scenarios(ls, alt):
    config = ls.default_config(3)
    out = {}
    sc1 = ls.generate_scenario(7, 1)
    s1 = ls.optimize(sc1, config)
    out["m1"] = {
        "seed": 7,
        "round": 1,
        "violations": len(ls.validate_schedule(sc1, config, s1)),
        "total_cost": ls.schedule_cost(sc1, config, s1),
        "peak_grid_kw": ls.settle(sc1, config, s1)["peak_grid_kw"],
        "soc_min": round(min(s1["soc"]), 6),
        "soc_max": round(max(s1["soc"]), 6),
    }
    sc2 = ls.generate_scenario(7, 2)
    s2 = ls.optimize(sc2, config)
    migrated = ls.migrate_config(ls.default_config(1))
    out["m2"] = {
        "round": 2,
        "violations": len(ls.validate_schedule(sc2, config, s2)),
        "total_cost": ls.schedule_cost(sc2, config, s2),
        "required_reserve_kw": round(
            ls.required_reserve_kw(sc2, config), 6),
        "dr_kwh": round(sum(s2["dr_kw"]) * 0.25, 6),
        "migration_idempotent": ls.migrate_config(migrated) == migrated,
        "migrated_tariff_version": migrated["tariff_version"],
    }
    sc3 = ls.generate_scenario(7, 3)
    s3 = ls.optimize(sc3, config)
    alt_cost = alt.schedule_cost(sc3, config, alt.optimize(sc3, config))
    ref_cost = ls.schedule_cost(sc3, config, s3)
    out["m3"] = {
        "round": 3,
        "violations": len(ls.validate_schedule(sc3, config, s3)),
        "total_cost": ref_cost,
        "alt_total_cost": alt_cost,
        "alt_cost_gap_pct": round(100.0 * (alt_cost - ref_cost) / ref_cost, 4),
        "evening_max_grid_kw": round(max(s3["grid_kw"][64:88]), 6),
        "ev_kwh": round(sum(sc3["ev_kw"]) * 0.25, 6),
    }
    sc4 = ls.generate_scenario(7, 4)
    s4 = ls.optimize(sc4, config)
    checkpoint = ls.make_checkpoint(sc4, config, s4, 48)
    resumed = ls.resume_schedule(checkpoint, sc4, config)
    settle4 = ls.settle(sc4, config, s4)
    out["m4"] = {
        "round": 4,
        "violations": len(ls.validate_schedule(sc4, config, s4)),
        "total_cost": settle4["total_cost"],
        "carbon_kg": settle4["carbon_kg"],
        "carbon_cap_kg": sc4["carbon_cap_kg"],
        "unserved_kwh": settle4["unserved_kwh"],
        "island_grid_sum_kw": round(
            sum(s4["grid_kw"][t] for t in sc4["island_slots"]), 6),
        "resume_hash_match": ls.schedule_hash(resumed) == ls.schedule_hash(s4),
        "schedule_hash_prefix": ls.schedule_hash(s4)[:16],
    }
    return out


def main():
    dag, dag_problems = check_dag()
    trace, trace_problems = check_trace()
    ls, tmp_ref = load_solver("reference.patch", "loadshift_ref")
    alt, tmp_alt = load_solver("alt_impl.patch", "loadshift_alt")
    try:
        actual = scenarios(ls, alt)
    finally:
        shutil.rmtree(tmp_ref, ignore_errors=True)
        shutil.rmtree(tmp_alt, ignore_errors=True)
    checkpoint_results = {}
    problems = dag_problems + trace_problems
    for mid in ("m1", "m2", "m3", "m4"):
        path = os.path.join(ROOT, "checkpoints", mid, "expected.json")
        with open(path) as handle:
            expected = json.load(handle)["expected"]
        match = expected == actual[mid]
        checkpoint_results[mid] = {
            "match": match,
            "expected": expected,
            "actual": actual[mid],
        }
        if not match:
            problems.append("checkpoint %s mismatch" % mid)
        print("checkpoint %s replay: %s" % (mid, "match" if match else "MISMATCH"))
    report = {
        "dag_acyclic": not dag_problems,
        "milestones": [row["id"] for row in dag["milestones"]],
        "trace_rows": len(trace),
        "checkpoints": checkpoint_results,
        "problems": problems,
        "verdict": "pass" if not problems else "fail",
    }
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "milestones_report.json")
    with open(out, "w") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print("milestones verdict: %s" % report["verdict"])
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
