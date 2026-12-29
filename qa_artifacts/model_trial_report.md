# Isolated model trial report

Setup: one model attempt in a temporary directory containing
only instruction.md, the starter loadshift.py, and seed.txt
(seed 7). No tests, solution, checkpoints, or qa_artifacts
were available during the attempt. The resulting file was
scored afterwards with qa_artifacts/run_model_trial.py, which
stages it with the verifier suite in an isolated copy.

Trial started: 2026-12-29T14:26:40Z
Trial ended: 2026-12-29T14:32:01Z
Scoring started: 2026-12-29T14:32:41.546146+00:00
Scoring ended: 2026-12-29T14:32:43.896209+00:00
Scoring duration seconds: 2.35
Token usage: unknown (recorded as null, never estimated)

Suite result: 55 tests run, 55 passed, 0 failures, 0 errors, exit code 0.

Trial note: DP over discretized SOC with peak cap and carbon shadow price search; own checks feasible all rounds seeds 7 and 42, seed 7 costs R1 309.59 R2 291.27 R3 386.28 R4 408.48. First scoring passed 53/53; spec gaps it reported (reserve energy backing formula, prefix_hash definition, migration edge cases, negative value reason codes) were then clarified in instruction.md with two tests added, and this rescoring of the same trial file passes 55/55.
