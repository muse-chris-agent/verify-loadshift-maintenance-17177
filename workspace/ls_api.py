# SPDX-License-Identifier: MIT
"""HTTP API over the microgrid dispatch service.

LoadshiftApi holds the route logic so checks can call it directly.
make_server binds that logic to a ThreadingHTTPServer listening on
a real TCP port. Scheduler behavior comes from an injected callback
object, normally the loadshift facade module passed by the main
entry point, so the HTTP layer always runs the current public
contract implementation. Health performs a real Postgres SELECT 1
through pg8000 and a real Redis PING whenever those hosts are
configured, and reports each side separately.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

import ls_carbon
import ls_checkpoint
import ls_diagnostics
import ls_feeder
import ls_fleet
import ls_profiles
import ls_reporting
import ls_storage
import ls_tariff
from ls_cache import ScheduleCache
from ls_db import PersistenceError, ScheduleDb
from ls_service_config import ServiceConfig


class LoadshiftApi:
    """Route logic for health, optimize, validate, and run reads."""

    def __init__(self, config=None, scheduler=None, db=None,
                 cache=None, persistence_enabled=True):
        self.config = config or ServiceConfig()
        self.scheduler = scheduler
        self.db = db or ScheduleDb(self.config)
        self.cache = cache or ScheduleCache(self.config)
        self.persistence_enabled = persistence_enabled
        self.readiness = {}

    def _scheduler(self):
        if self.scheduler is not None:
            return self.scheduler
        import loadshift as facade
        self.scheduler = facade
        return facade

    def handle(self, method, path, payload=None):
        payload = payload or {}
        if not isinstance(payload, dict):
            return 400, {"error": "invalid_json_object"}
        try:
            if method == "GET" and path == "/health":
                return self._health()
            if method == "GET" and path == "/catalog":
                return 200, self._catalog()
            if method == "POST" and path == "/optimize":
                return self._optimize(payload)
            if method == "POST" and path == "/validate":
                return self._validate(payload)
            if method == "GET" and path.startswith("/runs/"):
                return self._get_run(path[len("/runs/"):])
            return 404, {"error": "not_found", "path": path}
        except PersistenceError as exc:
            return 503, {"error": "persistence_failed",
                         "detail": str(exc)}
        except ValueError as exc:
            return 422, {"error": "invalid_request",
                         "detail": str(exc)}

    def _infra_status(self):
        database = "not_configured"
        cache = "not_configured"
        healthy = True
        if self.db.configured:
            try:
                database = "ok" if self.db.ping() else "error"
            except Exception:
                database = "error"
            healthy = healthy and database == "ok"
        elif self.config.require_live_infra:
            database = "error"
            healthy = False
        if self.cache.configured:
            try:
                cache = "ok" if self.cache.ping() else "error"
            except Exception:
                cache = "error"
            healthy = healthy and cache == "ok"
        elif self.config.require_live_infra:
            cache = "error"
            healthy = False
        return healthy, database, cache

    def _health(self):
        healthy, database, cache = self._infra_status()
        body = {
            "status": "ok" if healthy else "error",
            "database": database,
            "cache": cache,
            "config": self.config.describe(),
            "db": self.db.describe(),
            "cache_backend": self.cache.describe(),
        }
        return (200 if healthy else 503), body

    def _catalog(self):
        scheduler = self._scheduler()
        scenario = scheduler.generate_scenario(7, 4)
        return {
            "slots": scheduler.SLOTS,
            "reason_codes": list(scheduler.REASON_CODES),
            "tariff_v1": ls_tariff.tariff_summary(1),
            "tariff_v3": ls_tariff.tariff_summary(3),
            "scenario": ls_profiles.profile_summary(scenario),
            "fleet": ls_fleet.fleet_summary(scenario),
        }

    def _scenario_and_config(self, payload):
        scheduler = self._scheduler()
        seed = int(payload.get("seed", 7))
        round_no = int(payload.get("round", 4))
        scenario = scheduler.generate_scenario(seed, round_no)
        raw_config = payload.get("config")
        if raw_config is None:
            config = scheduler.default_config(3)
        else:
            config = scheduler.migrate_config(raw_config)
        return scheduler, scenario, config

    def _optimize(self, payload):
        scheduler, scenario, config = self._scenario_and_config(payload)
        schedule = scheduler.optimize(scenario, config)
        violations = scheduler.validate_schedule(scenario, config, schedule)
        settlement = scheduler.settle(scenario, config, schedule)
        digest = scheduler.schedule_hash(schedule)
        snapshot = scheduler.make_checkpoint(scenario, config, schedule, 48)
        summary = ls_reporting.summarize_schedule(scenario, schedule)
        record = {
            "seed": scenario["seed"],
            "round": scenario["round"],
            "tariff_version": scenario["tariff_version"],
            "schedule_hash": digest,
            "settlement": settlement,
            "violations": violations,
            "violation_count": len(violations),
            "summary": summary,
            "carbon": ls_carbon.carbon_summary(scenario, config, schedule),
            "feeder": ls_feeder.feeder_summary(scenario, schedule),
            "storage": ls_storage.storage_summary(schedule, config),
            "diagnostics": ls_diagnostics.diagnose_schedule(
                scenario, config, schedule),
            "snapshot": ls_checkpoint.checkpoint_summary(snapshot),
            "schedule": schedule,
        }
        persisted = {"database": False, "cache": False, "run_id": None}
        if self.persistence_enabled:
            if self.db.configured:
                persisted["run_id"] = self.db.persist_run(
                    scenario, schedule, settlement, digest,
                    snapshot=snapshot)
                persisted["database"] = True
            changed = self.cache.put_run(record)
            persisted["cache"] = True
            persisted["cache_changed"] = changed
            persisted["cache_key"] = self.cache.key_for(
                scenario["seed"], scenario["round"])
        record["persisted"] = persisted
        return 200, record

    def _validate(self, payload):
        scheduler, scenario, config = self._scenario_and_config(payload)
        schedule = payload.get("schedule")
        if not isinstance(schedule, dict):
            return 422, {"error": "schedule_required"}
        violations = scheduler.validate_schedule(scenario, config, schedule)
        return 200, {
            "seed": scenario["seed"],
            "round": scenario["round"],
            "violations": violations,
            "violation_count": len(violations),
            "settlement": scheduler.settle(scenario, config, schedule),
            "schedule_hash": scheduler.schedule_hash(schedule),
        }

    def _get_run(self, tail):
        parts = [unquote(piece) for piece in tail.split("/") if piece]
        if len(parts) != 2:
            return 404, {"error": "run_not_found", "path": tail}
        try:
            seed = int(parts[0])
            round_no = int(parts[1])
        except ValueError:
            return 404, {"error": "run_not_found", "path": tail}
        cached = None
        if self.persistence_enabled:
            try:
                cached = self.cache.get_run(seed, round_no)
            except PersistenceError:
                cached = None
        if cached is not None:
            cached = dict(cached)
            cached["source"] = "cache"
            return 200, cached
        if self.persistence_enabled and self.db.configured:
            stored = self.db.load_run(seed, round_no)
            if stored is not None:
                stored["source"] = "database"
                self.cache.put_run({
                    "seed": seed,
                    "round": round_no,
                    "schedule_hash": stored["schedule_hash"],
                    "settlement": stored["settlement"],
                    "schedule": stored["schedule"],
                })
                return 200, stored
        return 404, {"error": "run_not_found", "seed": seed,
                     "round": round_no}


def make_handler(api):
    class LoadshiftRequestHandler(BaseHTTPRequestHandler):
        server_version = "LoadshiftDispatch/3.0"

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

        def _dispatch(self, method):
            parsed = urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            payload = {}
            if raw:
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    self._send(400, {"error": "invalid_json"})
                    return
            status, body = api.handle(method, parsed.path, payload)
            self._send(status, body)

        def _send(self, status, body):
            data = json.dumps(body, sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format, *args):
            return

    return LoadshiftRequestHandler


def make_server(host, port, api=None, config=None, scheduler=None):
    config = config or ServiceConfig()
    api = api or LoadshiftApi(config=config, scheduler=scheduler)
    server = ThreadingHTTPServer((host, int(port)), make_handler(api))
    server.daemon_threads = True
    server.loadshift_api = api
    return server


def serve(host, port, api=None, config=None, scheduler=None):
    server = make_server(host, port, api=api, config=config,
                         scheduler=scheduler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
