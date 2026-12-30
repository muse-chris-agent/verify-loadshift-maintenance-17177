# Solver workspace

Edit the package in this directory. loadshift.py is the facade
the verifier imports; the ls_*.py modules beside it hold the
tariff calendars, config schemas, scenario generation, storage
model, reserve sizing, feasibility checks, settlement ledger,
dispatch planning, schedule snapshots, and operator reporting.
The full contract is in the task instruction.md: maintain the
96 slot microgrid scheduler across four evolution rounds, keep
every invariant (power balance within 1e-6 kW, SOC 10 to 95
percent, ramp, derated feeder, reserve without double counting,
carbon cap) and keep the round 1 entry point compatible.
Standard library only, deterministic, no network.
