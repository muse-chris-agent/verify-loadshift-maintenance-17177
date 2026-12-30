# SPDX-License-Identifier: MIT
"""Postgres persistence for dispatch planning runs.

When PGHOST is configured this adapter opens real TCP connections
through pg8000.dbapi, writes the scenario run row, all 96 schedule
slot rows, the settlement row, and a snapshot row inside one
transaction, and reads runs back the same way. Every cursor and
connection is closed in a finally block. When no database host is
configured the adapter reports that state plainly and the service
layer keeps its records in process memory for offline checks.
"""

from contextlib import contextmanager
from decimal import Decimal

try:
    import pg8000.dbapi
except ImportError:  # driver installed by the task image
    pg8000 = None

from ls_constants import SCHEDULE_FIELDS, SLOTS
from ls_service_config import ServiceConfig

SLOT_COLUMNS = (
    "slot", "grid_kw", "pv_used_kw", "charge_kw", "discharge_kw",
    "dr_kw", "unserved_kw", "reserve_kw", "soc",
)

SETTLEMENT_COLUMNS = (
    "energy_cost", "dr_payment", "degradation_cost", "unserved_kwh",
    "unserved_cost", "peak_grid_kw", "demand_charge", "grid_kwh",
    "carbon_kg", "total_cost",
)


class PersistenceError(RuntimeError):
    """Raised when a configured backing service cannot be used."""


def _as_float(value):
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


class ScheduleDb:
    """Store and reload optimized runs in the loadshift schema."""

    def __init__(self, config=None, connect_factory=None):
        self.config = config or ServiceConfig()
        self._connect_factory = connect_factory

    @property
    def configured(self):
        return self.config.postgres_parts() is not None

    def describe(self):
        parts = self.config.postgres_parts()
        if parts is None:
            return {"configured": False, "driver": "pg8000"}
        return {
            "configured": True,
            "driver": "pg8000",
            "host": parts["host"],
            "port": parts["port"],
            "database": parts["database"],
            "user": parts["user"],
        }

    def _connect(self):
        parts = self.config.postgres_parts()
        if parts is None:
            raise PersistenceError("postgres is not configured")
        if self._connect_factory is not None:
            return self._connect_factory(parts)
        if pg8000 is None:
            raise PersistenceError(
                "pg8000 driver is not installed in this environment")
        return pg8000.dbapi.connect(
            host=parts["host"],
            port=parts["port"],
            database=parts["database"],
            user=parts["user"],
            password=parts["password"],
        )

    @contextmanager
    def connection(self):
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def _cursor(self, conn):
        cursor = conn.cursor()
        try:
            yield cursor
        finally:
            cursor.close()

    def _call(self, operation, func):
        try:
            return func()
        except PersistenceError:
            raise
        except Exception as exc:
            raise PersistenceError(
                "postgres %s failed: %s" % (operation, exc))

    def _read(self, operation, statements):
        """Run read statements, return list of fetched row lists."""
        def run():
            results = []
            with self.connection() as conn:
                try:
                    with self._cursor(conn) as cursor:
                        for sql, params in statements:
                            cursor.execute(sql, params)
                            results.append(cursor.fetchall())
                finally:
                    conn.rollback()
            return results
        return self._call(operation, run)

    def ping(self):
        """True when a real SELECT 1 round trip succeeds."""
        if not self.configured:
            return False
        rows = self._read("ping", [("SELECT 1", ())])[0]
        return bool(rows and int(rows[0][0]) == 1)

    def table_names(self):
        if not self.configured:
            return []
        rows = self._read("table list", [(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'loadshift' ORDER BY table_name",
            (),
        )])[0]
        return [row[0] for row in rows]

    def run_count(self):
        if not self.configured:
            return 0
        rows = self._read("run count", [(
            "SELECT COUNT(*) FROM loadshift.scenario_runs", ())])[0]
        return int(rows[0][0]) if rows else 0

    def persist_run(self, scenario, schedule, settlement,
                    schedule_hash, snapshot=None):
        """Write one optimized run in a single transaction.

        Returns the scenario_runs primary key. Rewriting the same
        seed and round replaces slot and settlement rows in place,
        so repeated optimize calls stay idempotent in row counts.
        """
        if not self.configured:
            return None
        seed = int(scenario["seed"])
        round_no = int(scenario["round"])

        def run():
            with self.connection() as conn:
                try:
                    with self._cursor(conn) as cursor:
                        cursor.execute(
                            "INSERT INTO loadshift.scenario_runs "
                            "(seed, round_no, tariff_version, "
                            "carbon_cap_kg) VALUES (%s, %s, %s, %s) "
                            "ON CONFLICT (seed, round_no) DO UPDATE SET "
                            "tariff_version = EXCLUDED.tariff_version, "
                            "carbon_cap_kg = EXCLUDED.carbon_cap_kg "
                            "RETURNING run_id",
                            (seed, round_no,
                             int(scenario["tariff_version"]),
                             scenario.get("carbon_cap_kg")),
                        )
                        run_id = int(cursor.fetchone()[0])
                        slot_sql = (
                            "INSERT INTO loadshift.schedule_slots "
                            "(run_id, slot, grid_kw, pv_used_kw, "
                            "charge_kw, discharge_kw, dr_kw, "
                            "unserved_kw, reserve_kw, soc) VALUES "
                            "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                            "ON CONFLICT (run_id, slot) DO UPDATE SET "
                            "grid_kw = EXCLUDED.grid_kw, "
                            "pv_used_kw = EXCLUDED.pv_used_kw, "
                            "charge_kw = EXCLUDED.charge_kw, "
                            "discharge_kw = EXCLUDED.discharge_kw, "
                            "dr_kw = EXCLUDED.dr_kw, "
                            "unserved_kw = EXCLUDED.unserved_kw, "
                            "reserve_kw = EXCLUDED.reserve_kw, "
                            "soc = EXCLUDED.soc"
                        )
                        for slot in range(SLOTS):
                            cursor.execute(slot_sql, (
                                run_id, slot,
                                schedule["grid_kw"][slot],
                                schedule["pv_used_kw"][slot],
                                schedule["charge_kw"][slot],
                                schedule["discharge_kw"][slot],
                                schedule["dr_kw"][slot],
                                schedule["unserved_kw"][slot],
                                schedule["reserve_kw"][slot],
                                schedule["soc"][slot],
                            ))
                        cursor.execute(
                            "INSERT INTO loadshift.settlements "
                            "(run_id, energy_cost, dr_payment, "
                            "degradation_cost, unserved_kwh, "
                            "unserved_cost, peak_grid_kw, "
                            "demand_charge, grid_kwh, carbon_kg, "
                            "total_cost, schedule_hash) VALUES "
                            "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                            "%s, %s) ON CONFLICT (run_id) DO UPDATE SET "
                            "energy_cost = EXCLUDED.energy_cost, "
                            "dr_payment = EXCLUDED.dr_payment, "
                            "degradation_cost = "
                            "EXCLUDED.degradation_cost, "
                            "unserved_kwh = EXCLUDED.unserved_kwh, "
                            "unserved_cost = EXCLUDED.unserved_cost, "
                            "peak_grid_kw = EXCLUDED.peak_grid_kw, "
                            "demand_charge = EXCLUDED.demand_charge, "
                            "grid_kwh = EXCLUDED.grid_kwh, "
                            "carbon_kg = EXCLUDED.carbon_kg, "
                            "total_cost = EXCLUDED.total_cost, "
                            "schedule_hash = EXCLUDED.schedule_hash",
                            (run_id,)
                            + tuple(settlement[name]
                                    for name in SETTLEMENT_COLUMNS)
                            + (schedule_hash,),
                        )
                        if snapshot is not None:
                            cursor.execute(
                                "INSERT INTO loadshift.snapshots "
                                "(run_id, upto_slot, soc_at_snapshot, "
                                "prefix_hash, full_hash) VALUES "
                                "(%s, %s, %s, %s, %s) ON CONFLICT "
                                "(run_id, upto_slot) DO UPDATE SET "
                                "soc_at_snapshot = "
                                "EXCLUDED.soc_at_snapshot, "
                                "prefix_hash = EXCLUDED.prefix_hash, "
                                "full_hash = EXCLUDED.full_hash",
                                (run_id, int(snapshot["upto_slot"]),
                                 snapshot["soc_at_checkpoint"],
                                 snapshot["prefix_hash"],
                                 snapshot["full_hash"]),
                            )
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
            return run_id
        return self._call("persist run", run)

    def load_run(self, seed, round_no):
        """Reload a stored run, or None when seed and round miss."""
        if not self.configured:
            return None
        head, slots, settle_rows = self._read("load run", [
            ("SELECT run_id, seed, round_no, tariff_version, "
             "carbon_cap_kg FROM loadshift.scenario_runs "
             "WHERE seed = %s AND round_no = %s",
             (int(seed), int(round_no))),
            ("SELECT s.slot, s.grid_kw, s.pv_used_kw, s.charge_kw, "
             "s.discharge_kw, s.dr_kw, s.unserved_kw, s.reserve_kw, "
             "s.soc FROM loadshift.schedule_slots s "
             "JOIN loadshift.scenario_runs r ON r.run_id = s.run_id "
             "WHERE r.seed = %s AND r.round_no = %s ORDER BY s.slot",
             (int(seed), int(round_no))),
            ("SELECT st.energy_cost, st.dr_payment, "
             "st.degradation_cost, st.unserved_kwh, st.unserved_cost, "
             "st.peak_grid_kw, st.demand_charge, st.grid_kwh, "
             "st.carbon_kg, st.total_cost, st.schedule_hash "
             "FROM loadshift.settlements st "
             "JOIN loadshift.scenario_runs r ON r.run_id = st.run_id "
             "WHERE r.seed = %s AND r.round_no = %s",
             (int(seed), int(round_no))),
        ])
        if not head:
            return None
        schedule = {field: [0.0] * SLOTS for field in SCHEDULE_FIELDS}
        for row in slots:
            slot = int(row[0])
            for index, field in enumerate(SCHEDULE_FIELDS):
                schedule[field][slot] = _as_float(row[index + 1])
        settlement = None
        stored_hash = None
        if settle_rows:
            settlement = {
                name: _as_float(settle_rows[0][index])
                for index, name in enumerate(SETTLEMENT_COLUMNS)
            }
            stored_hash = settle_rows[0][len(SETTLEMENT_COLUMNS)]
        return {
            "run_id": int(head[0][0]),
            "seed": int(head[0][1]),
            "round": int(head[0][2]),
            "tariff_version": int(head[0][3]),
            "carbon_cap_kg": (
                _as_float(head[0][4]) if head[0][4] is not None else None),
            "slot_rows": len(slots),
            "schedule": schedule,
            "settlement": settlement,
            "schedule_hash": stored_hash,
        }

    def close(self):
        """No connection is held between operations."""
        return None
