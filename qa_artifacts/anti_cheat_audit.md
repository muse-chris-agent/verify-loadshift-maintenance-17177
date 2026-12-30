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
  and qa_artifacts. The Dockerfile copies only the workspace.
- The compose stack carries postgres:16-alpine and
  redis:7.2-alpine side services with healthchecks on an internal
  network; the solve service itself stays offline.

Behavioral evidence: the shipped workspace fails 30 of 80 tests
(29 failures, 1 error, a real gradient with 50 passing), the
reference and alternative implementations each pass 80 of 80,
five negative controls (hardcoded seed schedule, ignore R3
tariff, relax SOC floor, reserve double count, skip carbon cap)
are each rejected, and 32 of 32 semantic mutants are detected.
One isolated model trial given only instruction.md, the starter
package, and the public seed passed the 55 test suite in force
at scoring time; see qa_artifacts/model_trial_report.md.
