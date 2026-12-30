# Milestones M1 to M4

Dependency order is M1 to M2 to M3 to M4, with M4 also depending on
M2 (reserve and migration rules must survive the carbon and island
round). The machine readable graph is milestones/DAG.json. Each
milestone has a checkpoint under checkpoints/mN with expected.json
values recomputed by qa_artifacts/run_milestones.py against the
reference implementation in an isolated copy, an executable
check_mN.py script that runs the milestone scenario against the
workspace package and exits 0 only when its checks hold, and a
verify.sh wrapper that runs that script with bytecode writing
disabled, captures output to a log file (or to --out-dir when
given), and propagates the exit code without piping it away.

## M1: R1 baseline

Scenario fixtures, tariff v1, peak shaving, and storage arbitrage.
Exit standard: the starter fails the suite, the reference schedule
for seed 7 round 1 is feasible with zero violations, and checkpoint
m1 replays exactly (cost, peak grid, SOC band).

## M2: R2 reserve and migration

Demand response window, spinning reserve without double counting,
and config migration from v1 to v3. Exit standard: round 2 feasible,
required reserve and DR energy match checkpoint m2, migration is
idempotent and upgrades the tariff version.

## M3: R3 tariff, feeder, EV, dual solver comparison

Tariff v3, feeder derated to 128 kW in slots 64 to 87, fleet EV
load, and the alternative greedy plus local search solver. Exit
standard: round 3 feasible for both solvers, evening grid within
the derated cap, and the alt cost gap recorded in checkpoint m3
stays within a few percent of the reference.

## M4: R4 carbon, islanding, evidence pack

Carbon cap, island slots 60 to 63, checkpoint resume hash identity,
mutation and negative control evidence, and the integrity audit.
Exit standard: round 4 feasible under the carbon cap with zero
island grid use, resume hash identical, the live compose verify
service stores the run in Postgres and Redis through the HTTP API,
and bash verify.sh exits 0 with the checksum manifest verifying.
