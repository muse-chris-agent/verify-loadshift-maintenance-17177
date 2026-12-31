# verify-loadshift-maintenance

A Harbor task environment, version v3.0.0, for energy dispatch
maintained across four rounds of evolving requirements. The solver
maintains a 96 slot (15 minute) microgrid scheduler: R1 peak
shaving and storage arbitrage, R2 demand response and spinning
reserve without double counting, R3 tariff table v3 with a derated
feeder, fleet EV load, and idempotent config migration from v1 to
v3, and R4 a carbon cap with islanded supply while the round 1
interface stays compatible. Around the scheduler, an operator
stack persists optimized runs in Postgres through pg8000, caches
them in Redis, and serves them over a ThreadingHTTPServer API.

Start from the acceptance behavior in instruction.md. The verifier
proves that behavior in three directions: the shipped workspace
fails, the reference patch (dynamic programming over discretized
SOC, repaired in place across the config, reserve, validation,
settlement, optimizer, and snapshot modules) passes, and a second
implementation (a table driven dispatch engine with greedy rules,
repair, and local search, bound in through the facade) also passes
within a few percent on cost. Both implementations keep the
service stack working, because the API calls the facade module as
an injected scheduler callback. Negative controls and mutation
testing show the suite rejects partial and shortcut work: a
hardcoded seed schedule, ignoring the R3 tariff, a relaxed SOC
floor, reserve double counting, and a skipped carbon cap are each
rejected with a named reason code.

## Layout

1. task.yaml and instruction.md define the task contract.
2. workspace/ holds the solver package: loadshift.py facade plus
   ls_*.py modules for tariffs, config, scenarios, storage,
   reserve, validation, settlement, planning, snapshots, fleet,
   feeder, carbon, diagnostics, profiles, reporting, service
   configuration, Postgres persistence, Redis caching, the HTTP
   API, and the operator CLI. The facade imports and exercises
   every module in its stack check.
3. tests/ holds the verifier suite: behavior tests, extended
   module tests, anti cheat integrity checks, offline service
   stack tests, and a live integration suite that runs when
   REQUIRE_LIVE_INFRA=1 or PGHOST is set. test.sh is the offline
   entrypoint.
4. solution/ holds solve.sh (ALT=1 selects the alternative, an
   optional argument names the target tree), the reference and
   alternative patches, and apply_patch.py, a pure Python unified
   diff applier, so verification needs no external patch or git
   binary (neither is present in the python:3.12.7-slim-bookworm
   image).
5. qa_artifacts/ holds the verification entrypoint, real run logs,
   mutation and milestone reports, the SPDX inventory and
   compliance scan, the anti cheat audit, and the checksum
   manifest.
6. milestones/ and checkpoints/ hold the M1 to M4 breakdown, the
   dependency graph in milestones/DAG.json, per milestone
   expectations, an executable check script, and a verify.sh
   wrapper in each checkpoint directory. milestones.md mirrors
   the breakdown at top level.
7. db/init/ holds the single Postgres schema file for scenario
   runs, schedule slots, settlements, and snapshots. fixtures/
   holds the public seed list. requirements.lock pins pg8000,
   redis, and their transitive dependencies.
8. audit/integrity_audit.md holds the integrity audit.
9. LICENSE_AND_PROVENANCE.md and PROVENANCE.md record origin and
   licensing. image-manifest.json records the pinned images.

## Verify

    bash verify.sh
    sha256sum -c qa_artifacts/checksums.sha256
    docker compose run --rm verify

verify.sh delegates to qa_artifacts/verify_all.sh, which stages
isolated copies, runs the starter, reference, and alternative
suites offline, then negative controls, mutation testing,
milestone replay, and the SPDX scan, without modifying the
repository. The compose stack runs five services on an internal
bridge network: db (postgres:16.4-alpine, schema from db/init/,
pg_isready healthcheck), cache (redis:7.2-alpine, redis-cli ping
healthcheck), api (python3 -B loadshift.py serve on port 8080
with a /health healthcheck that performs a real Postgres
SELECT 1 and a real Redis PING), solve (plain python:3.12.7-slim-bookworm image with no build
context, only the workspace mounted, networking disabled,
non-root, read-only root filesystem, so a solver there cannot see tests,
solution, checkpoints, or verification artifacts), and verify
(the full suite with PGHOST=db, REDIS_HOST=cache,
API_BASE_URL=http://api:8080, and REQUIRE_LIVE_INFRA=1, waiting
on db, cache, and api health). The Dockerfile installs
requirements.lock (pg8000==1.31.2 BSD-3-Clause, redis==5.2.1 MIT,
plus permissive transitive pins) and packages only the lock file,
workspace sources, db/init/, fixtures/, and instruction.md.
Resource limits for solve are 2 vCPU and 4 GB RAM.

Licensed under MIT. See LICENSE and LICENSE_AND_PROVENANCE.md for
the provenance record and the explicit grant covering AI model
training, evaluation, and modification.
