# Integrity audit

Version v3.0.0. This audit records what the shipped tree proves
mechanically. No fabricated trial record is kept in this
repository; solver quality evidence comes from the starter,
reference, and alternative runs, the negative controls, the
mutation report, and the live compose verification suite.

## Static scans over the solver workspace

Scans run over every Python module in the workspace package and
are enforced continuously by tests/test_anti_cheat.py:

1. Import whitelist: sys.stdlib_module_names minus subprocess,
   ctypes, multiprocessing, socket, pty, telnetlib, ftplib, and
   smtplib, plus pg8000, redis, and the first party loadshift
   modules. tempfile and pathlib remain allowed.
2. No hidden directory references: zero occurrences of the
   verifier, solution, checkpoint, audit, or qa artifact path
   prefixes, the reference patch name, or the alt patch name.
3. No memorized fixture identifiers and no secret shaped strings.
4. No unseeded randomness or clock: zero occurrences of
   time.time, datetime.now, random.random(, random.choice(.
   Randomness enters only through random.Random(seed) in the
   scenario generator; cache expiry uses a monotonic clock.
5. Real infrastructure surface: pg8000.dbapi.connect against
   Postgres when PGHOST is set, redis.Redis ping, setex, get,
   delete, and sadd when REDIS_HOST is set, ThreadingHTTPServer
   for the API, SELECT 1 plus PING health probing, and finally
   block closing of every connection and client. Phrases that
   would describe fake components are rejected by the suite.
6. Package shape: at least 14 workspace modules and 55 KB of
   source, exactly one SQL file under db/init/, no duplicate
   file contents across workspace, schema, and fixtures, and the
   facade imports every workspace module. The stack check
   exercises every module at runtime.
7. Container isolation: the solve service mounts only
   ./workspace:/app with network_mode none; verifier material is
   not visible to it. The Dockerfile installs requirements.lock
   and packages only the lock file, workspace sources, db/init/,
   fixtures/, and instruction.md.
8. Compose wiring: db postgres:16.4-alpine with pg_isready,
   cache redis:7.2-alpine with redis-cli ping, api serving
   /health on the internal bridge network, and verify waiting on
   db, cache, and api health with PGHOST=db, REDIS_HOST=cache,
   API_BASE_URL=http://api:8080, and REQUIRE_LIVE_INFRA=1.
   Exactly one service is network isolated, and it is solve.
9. Checkpoint verify.sh scripts set PYTHONDONTWRITEBYTECODE=1,
   run python3 -B, support --out-dir, capture output to a log
   file, and propagate exit codes without tail or head pipes.

## Shortcut rejection evidence

1. Shipped workspace (nop): 95 tests run offline, 29 failures,
   1 error, 1 live suite skipped, so the baseline shows a real
   gradient while the service wiring tests pass. See
   qa_artifacts/baseline_nop.log.
2. Reference patch: 95 tests, all passing offline with the live
   suite skipped. Alternative patch: the same. The reference
   repairs six workspace modules in place; the alternative binds
   a table driven dispatch engine through the facade while
   keeping the service stack wired to that facade. Patch text
   similarity between the two is under 0.05.
3. Negative controls rejected 5 of 5: hardcoded seed schedule,
   ignore R3 tariff, relax SOC floor, reserve double count, skip
   carbon cap. See qa_artifacts/negative_rejects.log.
4. Mutation testing: 32 semantic mutants, all 32 detected, each
   listed with its result in qa_artifacts/mutation_report.json.
5. Checkpoint resume is hash identical to an uninterrupted run,
   and prefix drift, seed mismatch, and round mismatch raise
   instead of silently continuing. Milestone replay matches all
   four expected.json files.
6. Live integration: tests/test_live_integration.py runs under
   docker compose run --rm verify and connects directly with
   pg8000, redis-py, and urllib, independent of the service
   adapters. It proves health against real Postgres and Redis,
   a feasible round 4 optimize through the HTTP API inside the
   cost and carbon bounds, 96 slot rows plus settlement and
   snapshot rows in Postgres, and the run payload in Redis with
   a live TTL, index membership, and growing command counts.
   The starter fails that suite on feasibility, so live wiring
   alone cannot pass it.
7. Patches are applied by solution/apply_patch.py in pure
   Python, so verification needs no patch or git binary, neither
   of which is in the python:3.12-slim image. solution/solve.sh
   accepts an optional target root argument and ALT=1 for the
   alternative patch, and is idempotent for both. Both patches
   also pass git apply --check against the starter tree.

## Data and licensing

All profiles are synthetic and generated from fixed seeds. No
real grid data, no production data, no personal information, and
no third party content. Python dependencies are the permissive
pins in requirements.lock (pg8000 BSD-3-Clause, redis MIT, plus
transitive python-dateutil, scramp, asn1crypto, and tzdata), with
no GPL, AGPL, LGPL, SSPL, or MPL component. MIT license covering
AI model training, evaluation, and modification. See
LICENSE_AND_PROVENANCE.md, PROVENANCE.md, and
qa_artifacts/spdx_inventory.json.
