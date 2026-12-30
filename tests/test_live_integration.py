# SPDX-License-Identifier: MIT
"""Live Postgres, Redis, and HTTP integration checks.

These checks run when REQUIRE_LIVE_INFRA=1 or PGHOST is present, as
in docker compose run --rm verify. They connect directly with
pg8000, redis-py, and urllib, independent of the service adapters,
and prove that an optimized round 4 run lands in the real
database, the real cache, and the real HTTP API with a feasible
schedule inside the published cost bound. Offline runs skip.
"""

import json
import os
import unittest
import urllib.error
import urllib.request
import uuid
from contextlib import contextmanager
from decimal import Decimal

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))


@unittest.skipUnless(LIVE, "live infrastructure not configured")
class LiveIntegrationTests(unittest.TestCase):
    def setUp(self):
        import pg8000.dbapi
        import redis

        self.pg8000 = pg8000
        self.redis_module = redis
        self.api_base = os.environ.get(
            "API_BASE_URL", "http://api:8080").rstrip("/")
        self.pg_params = {
            "host": os.environ.get("PGHOST", "db"),
            "port": int(os.environ.get("PGPORT", "5432")),
            "database": os.environ.get("PGDATABASE", "loadshift"),
            "user": os.environ.get("PGUSER", "loadshift"),
            "password": os.environ.get("PGPASSWORD", ""),
        }
        self.redis_params = {
            "host": os.environ.get("REDIS_HOST", "cache"),
            "port": int(os.environ.get("REDIS_PORT", "6379")),
            "db": int(os.environ.get("REDIS_DB", "0")),
            "decode_responses": True,
            "socket_connect_timeout": 3,
            "socket_timeout": 3,
        }
        self.seed = 700000 + (uuid.uuid4().int % 200000)
        self.round_no = 4

    @contextmanager
    def pg_cursor(self):
        conn = self.pg8000.dbapi.connect(**self.pg_params)
        cursor = conn.cursor()
        try:
            yield cursor
            conn.rollback()
        finally:
            cursor.close()
            conn.close()

    @contextmanager
    def redis_client(self):
        client = self.redis_module.Redis(**self.redis_params)
        try:
            yield client
        finally:
            client.close()

    def http_json(self, method, path, payload=None):
        data = None
        headers = {}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            self.api_base + path, data=data, method=method,
            headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(
                    response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_live_postgres_redis_http_end_to_end(self):
        status, health = self.http_json("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["database"], "ok")
        self.assertEqual(health["cache"], "ok")

        probe_key = "live-probe:%d" % self.seed
        with self.redis_client() as client:
            self.assertTrue(client.ping())
            before = int(client.info("stats")["total_commands_processed"])
            self.assertTrue(client.setex(probe_key, 60, "ready"))
            self.assertEqual(client.get(probe_key), "ready")
            self.assertGreater(client.ttl(probe_key), 0)
            self.assertEqual(client.sadd(probe_key + ":set", "member"), 1)
            self.assertEqual(client.delete(probe_key), 1)
            self.assertEqual(client.delete(probe_key + ":set"), 1)

        status, record = self.http_json("POST", "/optimize", {
            "seed": self.seed, "round": self.round_no,
        })
        self.assertEqual(status, 200)
        self.assertEqual(record["seed"], self.seed)
        self.assertEqual(record["round"], self.round_no)
        self.assertEqual(record["violation_count"], 0)
        self.assertEqual(record["violations"], [])
        self.assertLessEqual(record["settlement"]["total_cost"], 455.0)
        self.assertLessEqual(
            record["settlement"]["carbon_kg"], 1000.0)
        self.assertTrue(record["persisted"]["database"])
        self.assertTrue(record["persisted"]["cache"])
        digest = record["schedule_hash"]
        self.assertEqual(len(digest), 64)
        for slot in (60, 61, 62, 63):
            self.assertEqual(record["schedule"]["grid_kw"][slot], 0.0)

        status, fetched = self.http_json(
            "GET", "/runs/%d/%d" % (self.seed, self.round_no))
        self.assertEqual(status, 200)
        self.assertEqual(fetched["schedule_hash"], digest)
        status, _missing = self.http_json("GET", "/runs/1/9")
        self.assertEqual(status, 404)

        with self.pg_cursor() as cursor:
            cursor.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'loadshift'")
            tables = {row[0] for row in cursor.fetchall()}
            self.assertTrue({
                "scenario_runs", "schedule_slots", "settlements",
                "snapshots",
            }.issubset(tables))
            cursor.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'loadshift' "
                "AND table_name = 'schedule_slots'")
            columns = {row[0] for row in cursor.fetchall()}
            self.assertTrue({
                "run_id", "slot", "grid_kw", "pv_used_kw", "charge_kw",
                "discharge_kw", "dr_kw", "unserved_kw", "reserve_kw",
                "soc",
            }.issubset(columns))
            cursor.execute(
                "SELECT run_id, tariff_version, carbon_cap_kg "
                "FROM loadshift.scenario_runs "
                "WHERE seed = %s AND round_no = %s",
                (self.seed, self.round_no))
            run_row = cursor.fetchone()
            self.assertIsNotNone(run_row)
            run_id = run_row[0]
            self.assertEqual(int(run_row[1]), 3)
            self.assertEqual(float(Decimal(str(run_row[2]))), 1000.0)
            cursor.execute(
                "SELECT COUNT(*), MIN(slot), MAX(slot), "
                "SUM(grid_kw) FROM loadshift.schedule_slots "
                "WHERE run_id = %s", (run_id,))
            slot_row = cursor.fetchone()
            self.assertEqual(int(slot_row[0]), 96)
            self.assertEqual(int(slot_row[1]), 0)
            self.assertEqual(int(slot_row[2]), 95)
            self.assertGreater(float(Decimal(str(slot_row[3]))), 0.0)
            cursor.execute(
                "SELECT COUNT(*) FROM loadshift.schedule_slots "
                "WHERE run_id = %s AND slot BETWEEN 60 AND 63 "
                "AND grid_kw <> 0", (run_id,))
            self.assertEqual(int(cursor.fetchone()[0]), 0)
            cursor.execute(
                "SELECT total_cost, carbon_kg, schedule_hash "
                "FROM loadshift.settlements WHERE run_id = %s",
                (run_id,))
            settle_row = cursor.fetchone()
            self.assertIsNotNone(settle_row)
            self.assertAlmostEqual(
                float(Decimal(str(settle_row[0]))),
                record["settlement"]["total_cost"], places=4)
            self.assertEqual(settle_row[2], digest)
            cursor.execute(
                "SELECT COUNT(*) FROM loadshift.snapshots "
                "WHERE run_id = %s AND upto_slot = 48", (run_id,))
            self.assertGreaterEqual(int(cursor.fetchone()[0]), 1)

        with self.redis_client() as client:
            key = "loadshift:run:%d:%d" % (self.seed, self.round_no)
            payload = client.get(key)
            self.assertIsNotNone(payload)
            cached = json.loads(payload)
            self.assertEqual(cached["schedule_hash"], digest)
            self.assertEqual(cached["seed"], self.seed)
            ttl = client.ttl(key)
            self.assertGreater(ttl, 0)
            self.assertLessEqual(ttl, 3600)
            self.assertTrue(client.sismember(
                "loadshift:runs", "%d:%d" % (self.seed, self.round_no)))
            after = int(client.info("stats")["total_commands_processed"])
            self.assertGreater(after, before)


if __name__ == "__main__":
    unittest.main()
