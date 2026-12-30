#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Mutation testing of the verifier suite.

Each mutant is one semantic change to the reference implementation,
applied in an isolated copy. A mutant is detected when the behavior
suite fails against it. The report lands in mutation_report.json
next to this script. Exit code 0 requires a detection rate of at least
95 percent.
"""

import argparse, importlib.util, os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _apply_patch(patch_name, tmp):
    # Pure Python unified diff applier: python:3.12-slim has no
    # external patch or git binary.
    spec = importlib.util.spec_from_file_location(
        "apply_patch", os.path.join(ROOT, "solution", "apply_patch.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.apply_patch(os.path.join(tmp, "solution", patch_name), root=tmp)

def stage(patch_name=None):
    tmp = tempfile.mkdtemp(prefix="loadshift-qa-")
    for name in ("workspace", "tests", "solution"):
        shutil.copytree(os.path.join(ROOT, name), os.path.join(tmp, name),
                        ignore=shutil.ignore_patterns("__pycache__"))
    for extra in ("docker-compose.yml", "Dockerfile",
                  "requirements.lock", "instruction.md"):
        shutil.copy(os.path.join(ROOT, extra), tmp)
    for extra_dir in ("fixtures", "db", "checkpoints"):
        shutil.copytree(os.path.join(ROOT, extra_dir),
                        os.path.join(tmp, extra_dir),
                        ignore=shutil.ignore_patterns("__pycache__"))
    if patch_name:
        _apply_patch(patch_name, tmp)
    return tmp

def run_suite(tmp):
    env = dict(os.environ)
    for name in ("PGHOST", "REDIS_HOST", "REQUIRE_LIVE_INFRA",
                  "API_BASE_URL", "APP_DIR"):
        env.pop(name, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover",
         "-s", "tests"],
        cwd=tmp, capture_output=True, text=True, timeout=300, env=env)
    output = proc.stdout + proc.stderr
    failed = []
    for line in output.splitlines():
        if line.startswith(("FAIL:", "ERROR:")):
            failed.append(line.split(":", 1)[1].strip())
    return proc.returncode, failed, output

def sabotage(tmp, replacements):
    # Anchors may live in any workspace module after the package
    # split; each anchor must occur exactly once across the tree.
    workspace = os.path.join(tmp, "workspace")
    paths = [os.path.join(workspace, name)
             for name in sorted(os.listdir(workspace))
             if name.endswith(".py")]
    texts = {path: open(path).read() for path in paths}
    for old, new in replacements:
        hits = [path for path in paths if old in texts[path]]
        total = sum(texts[path].count(old) for path in paths)
        if total != 1:
            raise RuntimeError("sabotage anchor not unique: " + old[:60])
        path = hits[0]
        texts[path] = texts[path].replace(old, new)
    for path in paths:
        open(path, "w").write(texts[path])

import json, time

MUTANTS = [('soc_floor_relaxed', 'SOC_MIN = 0.10', 'SOC_MIN = 0.02'), ('soc_ceiling_raised', 'SOC_MAX = 0.95', 'SOC_MAX = 1.05'), ('balance_tolerance_loose', 'BALANCE_TOL = 1e-6', 'BALANCE_TOL = 0.1'), ('tariff_v3_peak_stale', '_TARIFF_V3 = (0.07, 0.18, 0.38)', '_TARIFF_V3 = (0.07, 0.18, 0.32)'), ('tariff_v1_offpeak_wrong', '_TARIFF_V1 = (0.08, 0.16, 0.32)', '_TARIFF_V1 = (0.12, 0.16, 0.32)'), ('migration_keeps_old_tariff', 'migrated["tariff_version"] = 3', 'migrated["tariff_version"] = 1'), ('migration_eta_default_wrong', '"eta_charge": 0.95,', '"eta_charge": 0.80,'), ('migration_overwrites_explicit', '        if key not in migrated:', '        if True:'), ('reserve_frac_shrunk', '"reserve_frac": 0.10,', '"reserve_frac": 0.02,'), ('dr_rating_shrunk', '"dr_max_kw": 20.0,', '"dr_max_kw": 5.0,'), ('ramp_limit_inflated', '"ramp_kw_per_slot": 80.0,', '"ramp_kw_per_slot": 800.0,'), ('carbon_factor_understated', '"carbon_factor_kg_per_kwh": 0.55,', '"carbon_factor_kg_per_kwh": 0.20,'), ('demand_rate_zeroed', '"demand_rate_per_kw": 0.35,', '"demand_rate_per_kw": 0.0,'), ('degradation_zeroed', '"degradation_per_kwh": 0.01,', '"degradation_per_kwh": 0.0,'), ('unserved_penalty_shrunk', '"unserved_penalty_per_kwh": 2.50,', '"unserved_penalty_per_kwh": 0.10,'), ('feeder_derating_dropped', 'feeder[slot] = 128.0', 'feeder[slot] = 200.0'), ('ev_fleet_dropped', 'ev[slot] = round(24.0 * taper', 'ev[slot] = round(0.0 * taper'), ('island_slots_moved', 'island = list(range(60, 64))', 'island = list(range(72, 76))'), ('carbon_cap_inflated', '"carbon_cap_kg": 1000.0', '"carbon_cap_kg": 2000.0'), ('dr_window_moved', '"dr_window": list(range(68, 84))', '"dr_window": list(range(0, 16))'), ('soc_dynamics_eta_flipped', '- discharge / config["eta_discharge"]', '- discharge * config["eta_discharge"]'), ('balance_ignores_dr', 'supply = grid + pv_used + discharge + dr + unserved', 'supply = grid + pv_used + discharge + unserved'), ('reserve_double_counted', 'headroom = (config["max_discharge_kw"] - discharge) + dr_headroom', 'headroom = config["max_discharge_kw"] + dr_headroom'), ('reserve_energy_unchecked', 'if reserve * DT_HOURS > energy_headroom + 1e-9:', 'if False:'), ('feeder_check_loose', '        grid_prev = grid\n        if grid > scenario["feeder_cap_kw"][t] + 1e-9:', '        grid_prev = grid\n        if grid > scenario["feeder_cap_kw"][t] + 100.0:'), ('carbon_check_loose', 'if cap is not None and carbon_kg > cap + 1e-9:', 'if cap is not None and carbon_kg > cap * 10.0:'), ('hash_rounding_coarse', 'field: [round(float(v), 9) for v in schedule[field]]', 'field: [round(float(v), 1) for v in schedule[field]]'), ('resume_drift_unchecked', '        if schedule[field][:upto] != checkpoint["prefix"][field]:', '        if False:'), ('settle_tariff_flat', 'energy = sum(\n        schedule["grid_kw"][t] * DT_HOURS * tariff[t] for t in range(SLOTS))', 'energy = sum(\n        schedule["grid_kw"][t] * DT_HOURS * tariff[0] for t in range(SLOTS))'), ('scenario_seed_ignored', 'base_rng = random.Random(seed)', 'base_rng = random.Random(0)'), ('pv_forecast_shrunk', 'solar = 58.0 * math.exp', 'solar = 10.0 * math.exp'), ('evening_peak_shrunk', 'evening = 52.0 * math.exp', 'evening = 20.0 * math.exp')]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="")
    args = parser.parse_args()
    started = time.time()
    results = []
    for name, old, new in MUTANTS:
        tmp = stage("reference.patch")
        try:
            sabotage(tmp, [(old, new)])
            code, failed, _ = run_suite(tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        detected = code != 0
        results.append({
            "mutant": name,
            "detected": detected,
            "failing_tests": len(failed),
            "first_failure": failed[0] if failed else None,
        })
        print("%s: %s (%d failing tests)" % (
            name, "detected" if detected else "SURVIVED", len(failed)))
    detected_count = sum(1 for row in results if row["detected"])
    report = {
        "mutants_total": len(results),
        "mutants_detected": detected_count,
        "detection_rate": round(detected_count / len(results), 4),
        "results": results,
    }
    out_dir = args.out_dir or os.path.dirname(os.path.abspath(__file__))
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "mutation_report.json")
    with open(out, "w") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print("mutation detection rate: %d/%d = %.1f%%" % (
        detected_count, len(results), 100.0 * detected_count / len(results)))
    return 0 if report["detection_rate"] >= 0.95 else 1

if __name__ == "__main__":
    sys.exit(main())
