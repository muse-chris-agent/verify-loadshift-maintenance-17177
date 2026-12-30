#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Score an isolated model trial implementation.

The trial itself runs outside this repository: a model is given only
instruction.md, the starter workspace package, and the public
seed in a temporary directory, with no access to tests, solution,
checkpoints, or qa_artifacts. This script scores the resulting file
afterwards by copying it into an isolated staging tree with the
verifier suite and running the suite once. Real timestamps and the
real pass or fail counts are recorded to model_trial_log.jsonl and
model_trial_report.md. Token usage is recorded as null when unknown;
it is never estimated.

Usage:
    python3 qa_artifacts/run_model_trial.py TRIAL_LOADSHIFT_PY \
        --trial-started ISO8601 --trial-ended ISO8601
"""

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("trial_file")
    parser.add_argument("--trial-started", default=None)
    parser.add_argument("--trial-ended", default=None)
    parser.add_argument("--note", default="")
    args = parser.parse_args()

    started = time.time()
    started_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    tmp = tempfile.mkdtemp(prefix="loadshift-trial-score-")
    try:
        for name in ("workspace", "tests"):
            shutil.copytree(os.path.join(ROOT, name), os.path.join(tmp, name),
                            ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(args.trial_file, os.path.join(tmp, "workspace", "loadshift.py"))
        shutil.copy(os.path.join(ROOT, "docker-compose.yml"), tmp)
        shutil.copy(os.path.join(ROOT, "Dockerfile"), tmp)
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
            cwd=tmp, capture_output=True, text=True, timeout=600)
        output = proc.stdout + proc.stderr
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ended = time.time()
    ended_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

    ran = re.search(r"Ran (\d+) tests", output)
    failed = re.search(r"FAILED \(failures=(\d+)(?:, errors=(\d+))?", output)
    tests_run = int(ran.group(1)) if ran else None
    failures = int(failed.group(1)) if failed else 0
    errors = int(failed.group(2)) if failed and failed.group(2) else 0
    record = {
        "trial_started_at": args.trial_started,
        "trial_ended_at": args.trial_ended,
        "scoring_started_at": started_iso,
        "scoring_ended_at": ended_iso,
        "scoring_duration_seconds": round(ended - started, 3),
        "input_tokens": None,
        "output_tokens": None,
        "token_note": "unknown; not estimated",
        "tests_run": tests_run,
        "failures": failures,
        "errors": errors,
        "passed": (tests_run - failures - errors) if tests_run else None,
        "suite_exit_code": proc.returncode,
        "note": args.note,
    }
    with open(os.path.join(HERE, "model_trial_log.jsonl"), "w") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
    lines = [
        "# Isolated model trial report",
        "",
        "Setup: one model attempt in a temporary directory containing",
        "only instruction.md, the starter workspace package, and seed.txt",
        "(seed 7). No tests, solution, checkpoints, or qa_artifacts",
        "were available during the attempt. The resulting file was",
        "scored afterwards with qa_artifacts/run_model_trial.py, which",
        "stages it with the verifier suite in an isolated copy.",
        "",
        "Trial started: %s" % (args.trial_started or "unknown"),
        "Trial ended: %s" % (args.trial_ended or "unknown"),
        "Scoring started: %s" % started_iso,
        "Scoring ended: %s" % ended_iso,
        "Scoring duration seconds: %s" % record["scoring_duration_seconds"],
        "Token usage: unknown (recorded as null, never estimated)",
        "",
        "Suite result: %s tests run, %s passed, %s failures, %s errors,"
        " exit code %s." % (
            tests_run, record["passed"], failures, errors, proc.returncode),
        "",
    ]
    if args.note:
        lines += ["Trial note: " + args.note, ""]
    with open(os.path.join(HERE, "model_trial_report.md"), "w") as handle:
        handle.write("\n".join(lines))
    print("model trial scored: %s/%s passed, exit %d" % (
        record["passed"], tests_run, proc.returncode))
    return 0


if __name__ == "__main__":
    sys.exit(main())
