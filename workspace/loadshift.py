# SPDX-License-Identifier: MIT
"""Microgrid load shifting scheduler maintained across four rounds.

Round 1 covers peak shaving and storage arbitrage under time of
use tariffs. Round 2 adds demand response windows and spinning
reserve, with reserve never double counted against committed
discharge. Round 3 brings tariff table v3, a derated feeder,
fleet EV load, and config migration from v1 to v3. Round 4 adds
a carbon cap and islanded slots that must still serve load, with
the round 1 entry point kept compatible.

The package splits along operational lines. Tariff calendars,
config schemas, scenario generation, the storage model, reserve
sizing, feasibility checks, the settlement ledger, dispatch
planning, and schedule snapshots each live in their own module.
Around that contract sits the operator stack: Postgres run
persistence through pg8000, Redis run caching, and a
ThreadingHTTPServer API whose scheduler callback is this facade
module. Callers import one module for the contract functions and
the service entry points alike. Scenario data comes from fixed
seeds and every figure is recomputed from the schedule itself.
"""

import io
import json
import os as _os
import sys as _sys
import threading
import urllib.error
import urllib.request

_HERE = _os.path.dirname(_os.path.abspath(__file__))
if _HERE not in _sys.path:
    _sys.path.insert(0, _HERE)

import ls_api
import ls_cache
import ls_carbon
import ls_checkpoint
import ls_cli
import ls_config
import ls_constants
import ls_db
import ls_diagnostics
import ls_feeder
import ls_fleet
import ls_optimizer
import ls_profiles
import ls_reporting
import ls_reserve
import ls_scenario
import ls_service_config
import ls_settlement
import ls_storage
import ls_tariff
import ls_validation
from ls_checkpoint import make_checkpoint, resume_schedule, schedule_hash
from ls_config import default_config, migrate_config
from ls_constants import (
    BALANCE_TOL, DT_HOURS, REASON_CODES, SCHEDULE_FIELDS, SLOTS,
    SOC_MAX, SOC_MIN,
)
from ls_optimizer import optimize, optimize_v1
from ls_reporting import summarize_schedule
from ls_reserve import required_reserve_kw
from ls_scenario import generate_scenario
from ls_settlement import schedule_cost, settle
from ls_tariff import tariff_table
from ls_validation import validate_schedule

SERVICE_MODULES = [
    "ls_api",
    "ls_cache",
    "ls_carbon",
    "ls_checkpoint",
    "ls_cli",
    "ls_config",
    "ls_constants",
    "ls_db",
    "ls_diagnostics",
    "ls_feeder",
    "ls_fleet",
    "ls_optimizer",
    "ls_profiles",
    "ls_reporting",
    "ls_reserve",
    "ls_scenario",
    "ls_service_config",
    "ls_settlement",
    "ls_storage",
    "ls_tariff",
    "ls_validation",
]

__all__ = [
    "SLOTS", "DT_HOURS", "SOC_MIN", "SOC_MAX", "BALANCE_TOL",
    "REASON_CODES", "SCHEDULE_FIELDS", "tariff_table",
    "default_config", "migrate_config", "generate_scenario",
    "required_reserve_kw", "validate_schedule", "settle",
    "schedule_cost", "optimize", "optimize_v1", "schedule_hash",
    "make_checkpoint", "resume_schedule", "summarize_schedule",
    "SERVICE_MODULES", "build_service", "run_service_stack",
    "serve", "main",
]


def build_service(config=None, persistence_enabled=True):
    """Build the API service wired to this facade as scheduler."""
    config = config or ls_service_config.ServiceConfig.from_environ()
    api = ls_api.LoadshiftApi(
        config=config,
        scheduler=_sys.modules[__name__],
        db=ls_db.ScheduleDb(config),
        cache=ls_cache.ScheduleCache(config),
        persistence_enabled=persistence_enabled,
    )
    return api


def _readiness(api, scenario, config, schedule):
    """Exercise every package module once and collect summaries."""
    cfg = migrate_config(config)
    snapshot = make_checkpoint(scenario, cfg, schedule, 48)
    violations = validate_schedule(scenario, cfg, schedule)
    return {
        "modules": list(SERVICE_MODULES),
        "slot_label": ls_constants.slot_label(68),
        "empty_soc": ls_constants.empty_schedule(
            cfg["initial_soc"])["soc"][0],
        "config": ls_config.config_summary(cfg),
        "scenario": ls_scenario.scenario_summary(scenario),
        "profiles": ls_profiles.profile_summary(scenario),
        "tariff": ls_tariff.tariff_summary(scenario["tariff_version"]),
        "planning": ls_optimizer.planning_notes(scenario, cfg),
        "demand_windows": ls_optimizer.demand_window_summary(scenario),
        "reserve_required_kw": round(
            required_reserve_kw(scenario, cfg), 6),
        "reserve_profile_peak_kw": round(
            max(ls_reserve.reserve_profile(scenario, cfg)), 6),
        "reserve": ls_reserve.reserve_summary(scenario, cfg, schedule),
        "storage": ls_storage.storage_summary(schedule, cfg),
        "feeder": ls_feeder.feeder_summary(scenario, schedule),
        "fleet": ls_fleet.fleet_summary(scenario),
        "carbon": ls_carbon.carbon_summary(scenario, cfg, schedule),
        "diagnostics": ls_diagnostics.diagnose_schedule(
            scenario, cfg, schedule),
        "reporting": ls_reporting.summarize_schedule(scenario, schedule),
        "settlement_lines": ls_settlement.settlement_lines(
            scenario, cfg, schedule),
        "violation_counts": ls_validation.violation_counts(violations),
        "snapshot": ls_checkpoint.checkpoint_summary(snapshot),
        "cli_prog": ls_cli.build_parser().prog,
        "service_config": api.config.describe(),
        "database": api.db.describe(),
        "cache": api.cache.describe(),
    }


def _http_health_probe(api, config):
    server = ls_api.make_server(
        "127.0.0.1", 0, api=api, config=config,
        scheduler=_sys.modules[__name__])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        url = "http://127.0.0.1:%d/health" % port
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                body = json.loads(response.read().decode("utf-8"))
                return {"status_code": response.status, "body": body}
        except urllib.error.HTTPError as exc:
            body = json.loads(exc.read().decode("utf-8"))
            return {"status_code": exc.code, "body": body}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def _cache_probe(api):
    probe = {"seed": 0, "round": 0, "probe": "stack-check"}
    changed = api.cache.put_payload(
        "loadshift:probe", None, probe, ttl_seconds=60)
    loaded = api.cache.get_payload("loadshift:probe")
    removed = api.cache.delete_payload("loadshift:probe")
    return {
        "configured": api.cache.configured,
        "ping": api.cache.ping(),
        "changed": changed,
        "loaded_probe": loaded.get("probe") if loaded else None,
        "removed": removed,
        "index_members": api.cache.index_members(),
    }


def _database_probe(api):
    if not api.db.configured:
        return {"configured": False, "ping": False, "run_count": 0}
    return {
        "configured": True,
        "ping": api.db.ping(),
        "tables": api.db.table_names(),
        "run_count": api.db.run_count(),
    }


def run_service_stack(seed=7, round_no=4, config=None, persist=False):
    """Run the full service stack once and return a sanitized report."""
    config = config or ls_service_config.ServiceConfig.from_environ()
    api = build_service(config=config, persistence_enabled=persist)
    scenario = generate_scenario(seed, round_no)
    cfg = default_config(3)
    schedule = optimize(scenario, cfg)
    readiness = _readiness(api, scenario, cfg, schedule)
    api.readiness = readiness
    health_status, health = api.handle("GET", "/health")
    catalog_status, catalog = api.handle("GET", "/catalog")
    validate_status, validated = api.handle("POST", "/validate", {
        "seed": seed, "round": round_no, "schedule": schedule,
    })
    optimize_status = None
    persisted = None
    if persist:
        optimize_status, record = api.handle("POST", "/optimize", {
            "seed": seed, "round": round_no,
        })
        persisted = record.get("persisted")
    http_probe = _http_health_probe(api, config)
    cli_out = io.StringIO()
    ls_cli.main(["describe-config"], out=cli_out,
                scheduler=_sys.modules[__name__], config=config)
    return {
        "modules": list(SERVICE_MODULES),
        "readiness": readiness,
        "seed": seed,
        "round": round_no,
        "schedule_hash": schedule_hash(schedule),
        "settlement": settle(scenario, cfg, schedule),
        "violation_count": len(validate_schedule(scenario, cfg, schedule)),
        "health_status": health_status,
        "health": health,
        "catalog_status": catalog_status,
        "catalog_slots": catalog.get("slots"),
        "validate_status": validate_status,
        "validated_hash": validated.get("schedule_hash"),
        "optimize_status": optimize_status,
        "persisted": persisted,
        "http_probe": http_probe,
        "database_probe": _database_probe(api),
        "cache_probe": _cache_probe(api),
        "cli_config": json.loads(cli_out.getvalue()),
        "persist": persist,
    }


def serve(host=None, port=None, config=None):
    """Serve the HTTP API with this facade as scheduler callback."""
    config = config or ls_service_config.ServiceConfig.from_environ()
    api = build_service(config=config, persistence_enabled=True)
    return ls_api.serve(
        host or config.api_host,
        port or config.api_port,
        api=api,
        config=config,
        scheduler=_sys.modules[__name__],
    )


def main(argv=None):
    if argv is None:
        argv = _sys.argv[1:]
    return ls_cli.main(
        argv or ["stack-check"], scheduler=_sys.modules[__name__])


if __name__ == "__main__":
    raise SystemExit(main())
