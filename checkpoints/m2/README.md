# Checkpoint M2: R2 demand response and spinning reserve, config migration v1 to v3

Run check_m2.py in this directory against a solved workspace, or replay this checkpoint with python3 qa_artifacts/run_milestones.py from the repository root. The runner applies the reference patch (and the alternative patch for M3) in an isolated copy, recomputes the scenario values for seed 7, and compares them with expected.json in this directory. Exit code 0 means the checkpoint replays exactly.
