# Checkpoint M1: R1 baseline: scenario fixtures, tariff v1, peak shaving and storage arbitrage

Run check_m1.py in this directory against a solved workspace, or replay this checkpoint with python3 qa_artifacts/run_milestones.py from the repository root. The runner applies the reference patch (and the alternative patch for M3) in an isolated copy, recomputes the scenario values for seed 7, and compares them with expected.json in this directory. Exit code 0 means the checkpoint replays exactly.

verify.sh in this directory runs the check script with bytecode writing disabled, supports --out-dir for the log, and propagates the exit code.
