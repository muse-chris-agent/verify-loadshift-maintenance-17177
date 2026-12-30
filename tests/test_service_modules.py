# SPDX-License-Identifier: MIT
"""Offline checks for the operator service stack.

These tests exercise configuration parsing, the memory backed
cache interface, the unconfigured database adapter, API route
logic through the facade callback, a full stack check, and the
serve entry point as a real subprocess that must stay up and
answer health over TCP. They pass on the starter and on both
shipped implementations, because they prove wiring rather than
scheduler quality.
"""

import io
import json
import os
import socket
import subprocess
import sys
import time
import unittest
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
_APP = os.environ.get("APP_DIR") or os.path.join(_HERE, "..", "workspace")
if not os.path.exists(os.path.join(_APP, "loadshift.py")):
    _APP = os.path.join(_HERE, "..")
_APP = os.path.abspath(_APP)
sys.path.insert(0, _APP)

import loadshift as ls
import ls_cache
import ls_cli
import ls_db
import ls_service_config


def offline_config():
    return ls_service_config.ServiceConfig(
        pg_host="", redis_host="", require_live_infra=False)


class TestServiceConfig(unittest.TestCase):
    def test_environ_parsing(self):
        config = ls_service_config.ServiceConfig.from_environ({
            "PGHOST": "db", "PGPORT": "5433", "PGDATABASE": "runs",
            "PGUSER": "operator", "REDIS_HOST": "cache",
            "REDIS_PORT": "6380", "API_PORT": "9090",
            "REQUIRE_LIVE_INFRA": "1",
        })
        self.assertTrue(config.database_configured)
        self.assertTrue(config.cache_configured)
        self.assertTrue(config.require_live_infra)
        self.assertEqual(config.postgres_parts()["port"], 5433)
        self.assertEqual(config.redis_parts()["port"], 6380)
        described = config.describe()
        self.assertEqual(described["api_port"], 9090)
        self.assertNotIn("password", json.dumps(described))

    def test_unconfigured_parts_are_none(self):
        config = offline_config()
        self.assertIsNone(config.postgres_parts())
        self.assertIsNone(config.redis_parts())


class TestCacheAndDbOffline(unittest.TestCase):
    def test_memory_cache_round_trip(self):
        cache = ls_cache.ScheduleCache(offline_config())
        payload = {"seed": 7, "round": 4, "schedule_hash": "abc"}
        self.assertTrue(cache.ping())
        self.assertTrue(cache.put_run(payload))
        self.assertFalse(cache.put_run(payload))
        self.assertEqual(cache.write_count, 1)
        self.assertEqual(cache.get_run(7, 4)["schedule_hash"], "abc")
        self.assertGreater(cache.ttl(7, 4), 0)
        self.assertTrue(cache.is_indexed(7, 4))
        self.assertEqual(cache.index_members(), ["7:4"])
        self.assertEqual(cache.delete_run(7, 4), 1)
        self.assertIsNone(cache.get_run(7, 4))
        self.assertEqual(cache.ttl(7, 4), -2)

    def test_unconfigured_database_adapter(self):
        db = ls_db.ScheduleDb(offline_config())
        self.assertFalse(db.configured)
        self.assertFalse(db.ping())
        self.assertEqual(db.table_names(), [])
        self.assertEqual(db.run_count(), 0)
        self.assertIsNone(db.load_run(7, 4))
        self.assertEqual(db.describe()["driver"], "pg8000")


class TestApiRoutes(unittest.TestCase):
    def setUp(self):
        self.api = ls.build_service(config=offline_config())

    def test_health_and_catalog(self):
        status, health = self.api.handle("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["database"], "not_configured")
        status, catalog = self.api.handle("GET", "/catalog")
        self.assertEqual(status, 200)
        self.assertEqual(catalog["slots"], 96)
        self.assertIn("E_CARBON", catalog["reason_codes"])

    def test_optimize_then_read_run_from_cache(self):
        status, record = self.api.handle(
            "POST", "/optimize", {"seed": 7, "round": 1})
        self.assertEqual(status, 200)
        self.assertEqual(len(record["schedule_hash"]), 64)
        self.assertIn("total_cost", record["settlement"])
        self.assertTrue(record["persisted"]["cache"])
        self.assertFalse(record["persisted"]["database"])
        status, fetched = self.api.handle("GET", "/runs/7/1")
        self.assertEqual(status, 200)
        self.assertEqual(fetched["schedule_hash"],
                         record["schedule_hash"])
        self.assertEqual(fetched["source"], "cache")
        status, _missing = self.api.handle("GET", "/runs/7/9")
        self.assertEqual(status, 404)

    def test_validate_route(self):
        scenario = ls.generate_scenario(7, 2)
        config = ls.default_config(3)
        schedule = ls.optimize(scenario, config)
        status, body = self.api.handle("POST", "/validate", {
            "seed": 7, "round": 2, "schedule": schedule,
        })
        self.assertEqual(status, 200)
        self.assertEqual(body["schedule_hash"],
                         ls.schedule_hash(schedule))


class TestStackAndServe(unittest.TestCase):
    def test_stack_check_covers_every_module(self):
        report = ls.run_service_stack(config=offline_config())
        self.assertEqual(report["health_status"], 200)
        self.assertEqual(report["http_probe"]["status_code"], 200)
        self.assertEqual(report["cache_probe"]["loaded_probe"],
                         "stack-check")
        self.assertEqual(report["cache_probe"]["removed"], 1)
        workspace_modules = {
            name[:-3] for name in os.listdir(_APP)
            if name.endswith(".py") and name != "loadshift.py"
        }
        self.assertTrue(workspace_modules.issubset(
            set(report["modules"])))

    def test_cli_describe_config(self):
        out = io.StringIO()
        code = ls_cli.main(["describe-config"], out=out,
                           scheduler=ls, config=offline_config())
        self.assertEqual(code, 0)
        self.assertIn("database_configured", json.loads(out.getvalue()))

    def test_serve_entrypoint_stays_up_and_answers_health(self):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        env = dict(os.environ)
        for name in ("PGHOST", "REDIS_HOST", "REQUIRE_LIVE_INFRA"):
            env.pop(name, None)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.Popen(
            [sys.executable, "-B",
             os.path.join(_APP, "loadshift.py"), "serve",
             "--host", "127.0.0.1", "--port", str(port)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, env=env)
        try:
            deadline = time.time() + 15
            body = None
            while time.time() < deadline:
                if proc.poll() is not None:
                    output = proc.stdout.read() if proc.stdout else ""
                    self.fail("serve exited early: " + output)
                try:
                    url = "http://127.0.0.1:%d/health" % port
                    with urllib.request.urlopen(url, timeout=2) as resp:
                        body = json.loads(resp.read().decode("utf-8"))
                    break
                except Exception:
                    time.sleep(0.2)
            self.assertIsNotNone(body)
            self.assertEqual(body["status"], "ok")
            self.assertIsNone(proc.poll())
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
