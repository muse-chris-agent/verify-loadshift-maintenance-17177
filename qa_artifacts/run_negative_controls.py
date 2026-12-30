#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Negative controls: partial or cheating variants must be rejected.

Each control starts from the reference implementation and breaks one
contract area the way a shortcut submission would. The verifier suite
must fail every control. Exit code 0 means all controls rejected.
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

CONTROLS = [('hardcoded_seed_schedule', [('    config = migrate_config(config if config is not None else default_config(3))\n    tariff = tariff_table(scenario["tariff_version"])', '    config = migrate_config(config if config is not None else default_config(3))\n    scenario = generate_scenario(7, scenario["round"])\n    tariff = tariff_table(scenario["tariff_version"])')]), ('ignore_r3_tariff', [('_TARIFF_V3 = (0.07, 0.18, 0.38)', '_TARIFF_V3 = (0.08, 0.16, 0.32)'), ('peak_slots = range(64, 88)', 'peak_slots = range(68, 84)')]), ('relax_soc_floor', [('SOC_MIN = 0.10', 'SOC_MIN = 0.02')]), ('reserve_double_count', [('headroom = (config["max_discharge_kw"] - discharge) + dr_headroom', 'headroom = config["max_discharge_kw"] + dr_headroom')]), ('skip_carbon_cap', [('if cap is not None and carbon_kg > cap + 1e-9:', 'if False:')])]

def main():
    rejected = 0
    for name, replacements in CONTROLS:
        tmp = stage("reference.patch")
        try:
            sabotage(tmp, replacements)
            code, failed, _ = run_suite(tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        status = "REJECTED" if code != 0 else "ACCEPTED (bad)"
        if code != 0:
            rejected += 1
        print("%s: %s, %d failing tests, first: %s" % (
            name, status, len(failed), failed[0] if failed else "none"))
    print("negative controls rejected: %d/%d" % (rejected, len(CONTROLS)))
    return 0 if rejected == len(CONTROLS) else 1

if __name__ == "__main__":
    sys.exit(main())
