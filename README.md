# verify-loadshift-maintenance

A Harbor task environment for energy dispatch maintained across four
rounds of evolving requirements. The solver maintains a 96 slot
(15 minute) microgrid scheduler: R1 peak shaving and storage
arbitrage, R2 demand response and spinning reserve without double
counting, R3 tariff table v3 with a derated feeder, fleet EV load,
and idempotent config migration from v1 to v3, and R4 a carbon cap
with islanded supply while the round 1 interface stays compatible.

Start from the acceptance behavior in instruction.md. The verifier
proves that behavior offline in three directions: the unmodified
starter fails, the reference patch (dynamic programming over
discretized SOC) passes, and a second implementation (greedy rules
with repair and local search) also passes within a few percent on
cost. Negative controls and mutation testing show the suite rejects
partial and shortcut work: a hardcoded seed schedule, ignoring the
R3 tariff, a relaxed SOC floor, reserve double counting, and a
skipped carbon cap are each rejected with a named reason code.

## Layout

1. task.yaml and instruction.md define the task contract.
2. workspace/loadshift.py is the naive starter the solver edits.
3. tests/ holds the behavior only verifier suite (55 tests).
4. solution/ holds solve.sh, the reference and alternative patches,
   and apply_patch.py, a pure Python unified diff applier, so
   verification needs no external patch or git binary (neither is
   present in the python:3.12.7-slim-bookworm image).
5. qa_artifacts/ holds the verification entrypoint, real run logs,
   mutation and milestone reports, the model trial record, the anti
   cheat audit, and the checksum manifest.
6. milestones/ and checkpoints/ hold the M1 to M4 breakdown, the
   dependency graph, the trace log, and per milestone expectations.
   milestones.md and dependency-graph.json mirror them at top level.
7. audit/integrity_audit.md holds the integrity audit and the
   isolated model trial record.
8. docs/LICENSE_PROVENANCE.md and PROVENANCE.md record origin and
   licensing. image-manifest.json records the pinned base image.

## Verify

    bash verify.sh
    sha256sum -c qa_artifacts/checksums.sha256

verify.sh delegates to qa_artifacts/verify_all.sh, which stages
isolated copies and never modifies the repository. The solve service
in docker-compose.yml mounts only the workspace directory, so a
solver inside that container cannot see tests, solution, checkpoints,
or verification artifacts. The verifier service mounts the whole
task tree so checksum and report checks see every file. The image is python:3.12.7-slim-bookworm
with zero third party dependencies, so the build needs no package
downloads beyond the base image. Resource limits are 2 vCPU and
4 GB RAM with network disabled.

Licensed under MIT. See LICENSE and docs/LICENSE_PROVENANCE.md for
the provenance record and the explicit grant covering AI model
training, evaluation, and modification.
