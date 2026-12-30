# Integrity audit

## Isolated model trial

One model trial was run before delivery. The model received only
instruction.md, the starter workspace package, and seed.txt
(seed 7) in a temporary directory, with no access to tests,
solution, checkpoints, milestones, or qa_artifacts.

- Trial started: 2026-12-29T14:26:40Z
- Trial ended: 2026-12-29T14:32:01Z (about 5 minutes 21 seconds)
- Token usage: unknown, recorded as null in
  qa_artifacts/model_trial_log.jsonl, never estimated.
- Approach reported by the trial: dynamic programming over
  discretized SOC with peak cap and carbon shadow price search.
- Trial self-checks: feasible (zero violations) on all four rounds
  for seeds 7 and 42; seed 7 costs R1 309.59, R2 291.27,
  R3 386.28, R4 408.48, all inside the published bounds.
- Scoring afterwards with qa_artifacts/run_model_trial.py: first
  scoring passed 53 of 53 tests. The trial reported four spec gaps:
  the reserve energy backing formula (efficiency and start versus
  end of slot SOC), the prefix_hash definition, migration edge
  cases (missing version and fields), and reason codes for negative
  values and island reserve. instruction.md was clarified on all
  four points, the validator and two tests were updated to match,
  and rescoring the same trial file passed 55 of 55 tests. The
  final scoring record is in qa_artifacts/model_trial_log.jsonl
  and qa_artifacts/model_trial_report.md.

Conclusion: the specification is solvable from instruction.md plus
the starter alone, by an implementation independent of both shipped
solvers, and the clarified text now pins the points the trial had
to guess.

## Static scans over the solver workspace

Scans run over every Python module in the reference-applied
workspace package and are enforced continuously by
tests/test_anti_cheat.py:

- No network or process access: zero occurrences of import socket,
  import urllib, import requests, import subprocess, import http,
  os.system, eval(, exec(.
- No verifier material references: zero occurrences of tests/,
  solution/, checkpoints, qa_artifacts.
- No memorized fixture identifiers and no secret-shaped strings.
- No unseeded randomness or clock: zero occurrences of time.time,
  datetime.now, random.random(, random.choice(. Randomness enters
  only through random.Random(seed) in the scenario generator.
- Imports limited to the standard library plus the first party
  ls_*.py workspace modules.
- Container isolation: the solve service in docker-compose.yml
  mounts only ./workspace:/app with network_mode none; tests,
  solution, checkpoints, and qa_artifacts are not visible to it.
  This is asserted by test_solve_container_isolated_from_verifier.
  The db (postgres:16-alpine) and cache (redis:7.2-alpine)
  services run on an internal network with healthchecks and are
  not reachable from the solve container.

## Shortcut rejection evidence

- Shipped workspace (nop): 80 tests run, 29 failures and 1 error,
  50 passing, so the baseline shows a real gradient.
- Reference patch: 80 of 80 pass. Alternative patch: 80 of 80 pass.
  The reference repairs six workspace modules in place; the
  alternative binds a table driven dispatch engine through the
  facade. Patch text similarity between the two is under 0.05.
- Negative controls rejected 5 of 5: hardcoded seed schedule,
  ignore R3 tariff, relax SOC floor, reserve double count, skip
  carbon cap. See qa_artifacts/negative_rejects.log.
- Mutation testing: 32 semantic mutants, all 32 detected, each
  listed with its result in qa_artifacts/mutation_report.json.
- Checkpoint resume is hash identical to an uninterrupted run, and
  prefix drift, seed mismatch, and round mismatch raise instead of
  silently continuing.
- Patches are applied by solution/apply_patch.py in pure Python, so
  verification needs no patch or git binary, neither of which is in
  the python:3.12-slim image. solution/solve.sh accepts an optional
  target root argument and ALT=1 for the alternative patch, and is
  idempotent for both.

## Data and licensing

All profiles are synthetic and generated from fixed seeds. No real
grid data, no production data, no personal information, and no
third party content. Zero third party dependencies; MIT license
covering AI model training, evaluation, and modification. See
PROVENANCE.md, docs/LICENSE_PROVENANCE.md, and
qa_artifacts/spdx_inventory.json.
