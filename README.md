# verify-loadshift-maintenance

A Harbor task environment for energy dispatch maintained across four
rounds of evolving requirements. The solver maintains a 96 slot
(15 minute) microgrid scheduler: R1 peak shaving and storage
arbitrage, R2 demand response and spinning reserve without double
counting, R3 tariff table v3 with a derated feeder, fleet EV load,
and idempotent config migration from v1 to v3, and R4 a carbon cap
with islanded supply while the round 1 interface stays compatible.

Start from the acceptance behavior in instruction.md. The verifier
proves that behavior offline in three directions: the shipped
workspace fails, the reference patch (dynamic programming over
discretized SOC, repaired in place across the config, reserve,
validation, settlement, optimizer, and snapshot modules) passes,
and a second implementation (a table driven dispatch engine with
greedy rules, repair, and local search, bound in through the
facade) also passes within a few percent on cost. Negative controls and mutation testing show the suite rejects
partial and shortcut work: a hardcoded seed schedule, ignoring the
R3 tariff, a relaxed SOC floor, reserve double counting, and a
skipped carbon cap are each rejected with a named reason code.

## Layout

1. task.yaml and instruction.md define the task contract.
2. workspace/ holds the solver package: loadshift.py facade plus
   ls_*.py modules for tariffs, config, scenarios, storage,
   reserve, validation, settlement, planning, snapshots, fleet,
   feeder, carbon, diagnostics, profiles, and reporting.
3. tests/ holds the behavior only verifier suite (80 tests) and
   test.sh, its offline entrypoint.
4. solution/ holds solve.sh (ALT=1 selects the alternative, an
   optional argument names the target tree), the reference and
   alternative patches, and apply_patch.py, a pure Python unified
   diff applier, so verification needs no external patch or git
   binary (neither is present in the python:3.12.7-slim-bookworm
   image).
5. qa_artifacts/ holds the verification entrypoint, real run logs,
   mutation and milestone reports, the model trial record, the anti
   cheat audit, and the checksum manifest.
6. milestones/ and checkpoints/ hold the M1 to M4 breakdown, the
   dependency graph, the trace log, per milestone expectations,
   and an executable check script in each checkpoint directory.
7. db/init/ holds the Postgres schema for operator side records
   of scenario runs, schedule slots, settlements, and snapshots.
   milestones.md and dependency-graph.json mirror them at top level.
8. audit/integrity_audit.md holds the integrity audit and the
   isolated model trial record.
9. docs/LICENSE_PROVENANCE.md and PROVENANCE.md record origin and
   licensing. image-manifest.json records the pinned base image.

## Verify

    bash verify.sh
    sha256sum -c qa_artifacts/checksums.sha256

verify.sh delegates to qa_artifacts/verify_all.sh, which stages
isolated copies and never modifies the repository. The solve service
in docker-compose.yml mounts only the workspace directory with
networking disabled, so a solver inside that container cannot see
tests, solution, checkpoints, or verification artifacts. The db
service (postgres:16-alpine, schema from db/init/) and the cache
service (redis:7.2-alpine) sit on an internal network with
healthchecks for operator side persistence. The verifier service
mounts the whole task tree so checksum and report checks see every
file. The image is python:3.12.7-slim-bookworm with zero third
party dependencies, so the build needs no package downloads beyond
the base image. Resource limits are 2 vCPU and 4 GB RAM.

Licensed under MIT. See LICENSE and docs/LICENSE_PROVENANCE.md for
the provenance record and the explicit grant covering AI model
training, evaluation, and modification.
