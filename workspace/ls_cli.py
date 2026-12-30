# SPDX-License-Identifier: MIT
"""Command line entry point for dispatch operators.

Commands mirror the service surface: describe-config prints the
sanitized runtime settings, optimize runs one seeded scenario and
prints its settlement summary, stack-check exercises every module
plus the database, cache, and HTTP layers once, and serve starts
the ThreadingHTTPServer API and stays in the foreground. Scheduler
behavior arrives through an injected callback, normally the
loadshift facade module, so command output always reflects the
current public contract implementation.
"""

import argparse
import json
import sys

from ls_service_config import ServiceConfig


def build_parser():
    parser = argparse.ArgumentParser(prog="loadshift")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("describe-config")
    optimize = sub.add_parser("optimize")
    optimize.add_argument("--seed", type=int, default=7)
    optimize.add_argument("--round", type=int, default=4)
    optimize.add_argument("--persist", action="store_true")
    stack = sub.add_parser("stack-check")
    stack.add_argument("--seed", type=int, default=7)
    stack.add_argument("--round", type=int, default=4)
    stack.add_argument("--persist", action="store_true")
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="")
    serve.add_argument("--port", type=int, default=0)
    return parser


def _scheduler_callback(scheduler):
    if scheduler is not None:
        return scheduler
    import loadshift as facade
    return facade


def main(argv=None, out=None, scheduler=None, config=None):
    args = build_parser().parse_args(argv)
    stream = out if out is not None else sys.stdout
    config = config or ServiceConfig.from_environ()
    callback = _scheduler_callback(scheduler)
    if args.command == "describe-config":
        payload = config.describe()
    elif args.command == "optimize":
        api = callback.build_service(config=config)
        status, record = api.handle("POST", "/optimize", {
            "seed": args.seed, "round": args.round,
        }) if args.persist else (200, None)
        if record is None:
            scenario = callback.generate_scenario(args.seed, args.round)
            cfg = callback.default_config(3)
            schedule = callback.optimize(scenario, cfg)
            record = {
                "seed": scenario["seed"],
                "round": scenario["round"],
                "schedule_hash": callback.schedule_hash(schedule),
                "settlement": callback.settle(scenario, cfg, schedule),
                "violation_count": len(callback.validate_schedule(
                    scenario, cfg, schedule)),
            }
        payload = {"status": status, "run": {
            key: record[key] for key in (
                "seed", "round", "schedule_hash", "settlement",
                "violation_count") if key in record}}
        if "persisted" in record:
            payload["run"]["persisted"] = record["persisted"]
    elif args.command == "stack-check":
        payload = callback.run_service_stack(
            seed=args.seed, round_no=args.round, config=config,
            persist=args.persist)
        stream.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        health = payload.get("health", {})
        if config.require_live_infra and health.get("status") != "ok":
            return 1
        return 0
    elif args.command == "serve":
        host = args.host or config.api_host
        port = args.port or config.api_port
        return callback.serve(host=host, port=port, config=config)
    else:
        payload = {"error": "unknown_command"}
    stream.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
