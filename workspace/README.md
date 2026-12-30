# Solver workspace

Edit the package in this directory. loadshift.py is the facade the
verifier imports and the service entry point; the ls_*.py modules
beside it hold the tariff calendars, config schemas, scenario
generation, storage model, reserve sizing, feasibility checks,
settlement ledger, dispatch planning, schedule snapshots, operator
reporting, service configuration, Postgres persistence through
pg8000, Redis caching, the ThreadingHTTPServer API, and the
operator CLI. The full contract is in the task instruction.md:
maintain the 96 slot microgrid scheduler across four evolution
rounds, keep every invariant (power balance within 1e-6 kW, SOC
10 to 95 percent, ramp, derated feeder, reserve without double
counting, carbon cap), keep the round 1 entry point compatible,
and keep the service stack working through the facade callback.
Planning is deterministic from fixed seeds. Database and cache
access happen only when PGHOST or REDIS_HOST is configured.
