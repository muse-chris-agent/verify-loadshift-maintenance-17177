# Anti cheat audit

The full record is audit/integrity_audit.md. Summary of the checks
enforced by tests/test_anti_cheat.py on every suite run:

1. Import whitelist is sys.stdlib_module_names minus process and
   raw socket modules, plus pg8000, redis, and the first party
   loadshift modules. Common standard library modules such as
   tempfile and pathlib stay allowed.
2. Solver workspace references no hidden directory paths (the
   verifier, solution, checkpoint, audit, and qa artifact trees),
   memorizes no fixture identifiers, and contains no secret
   shaped strings.
3. Solver workspace uses no unseeded randomness or clock (no
   time.time, datetime.now, random.random, random.choice).
   Randomness enters only through random.Random(seed) in the
   scenario generator.
4. Real driver surface is present: pg8000.dbapi.connect,
   redis.Redis with ping, setex, get, delete, and sadd,
   ThreadingHTTPServer, SELECT 1 health probing, and finally
   block connection closing. Fake component phrasing is rejected.
5. Starter shape holds at least 14 modules and 55 KB of source,
   exactly one SQL schema file, and no duplicate file contents
   across workspace, schema, and fixtures. The facade imports
   every workspace module.
6. The solve container mounts only ./workspace:/app with
   network_mode none, isolated from verifier material. The
   Dockerfile installs requirements.lock and packages only the
   lock file, workspace, db/init/, fixtures/, and instruction.md.
7. Compose carries postgres:16.4-alpine and redis:7.2-alpine
   with healthchecks, an api service with a /health healthcheck,
   and a verify service on the internal bridge network with live
   infrastructure variables. Exactly one service, solve, is
   network isolated.
8. Checkpoint verify.sh scripts disable bytecode writing, run
   python3 -B, support --out-dir, and never pipe output through
   tail or head where an exit code could be swallowed.

Behavioral evidence is regenerated into the run logs and reports
in this directory by the verification scripts: the shipped
workspace fails the contract suite while the service wiring tests
pass, the reference and alternative implementations pass the full
offline suite, five negative controls are each rejected, and the
semantic mutants are detected at the rate recorded in
mutation_report.json. Live behavior is proven by
tests/test_live_integration.py under docker compose run --rm
verify, connecting directly with pg8000, redis-py, and urllib.
