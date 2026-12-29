# Anti cheat audit

The full record is audit/integrity_audit.md. Summary of the checks
enforced by tests/test_anti_cheat.py on every suite run:

- Solver workspace has no network or process access (no socket,
  urllib, requests, subprocess, http, os.system, eval, exec).
- Solver workspace does not reference verifier material (tests/,
  solution/, checkpoints, qa_artifacts).
- Solver workspace memorizes no fixture identifiers and contains no
  secret-shaped strings.
- Solver workspace uses no unseeded randomness or clock (no
  time.time, datetime.now, random.random, random.choice).
- The solve container mounts only ./workspace:/app with
  network_mode none, isolated from tests, solution, checkpoints,
  and qa_artifacts.

Behavioral evidence: starter fails 32 of 55 tests, reference and
alternative implementations pass 55 of 55, five negative controls
(hardcoded seed schedule, ignore R3 tariff, relax SOC floor,
reserve double count, skip carbon cap) are each rejected, and 32
semantic mutants are each detected. One isolated model trial given
only instruction.md, the starter, and the public seed passed the
full suite after scoring; see qa_artifacts/model_trial_report.md.
