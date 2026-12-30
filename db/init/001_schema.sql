-- SPDX-License-Identifier: MIT
-- Persistence schema for dispatch planning runs.
-- The solve container stays offline; these tables back the
-- operator side record of scenarios, schedules, settlements,
-- and snapshots written by the api service through pg8000.

CREATE SCHEMA IF NOT EXISTS loadshift;

CREATE TABLE IF NOT EXISTS loadshift.scenario_runs (
    run_id        BIGSERIAL PRIMARY KEY,
    seed          INTEGER NOT NULL,
    round_no      INTEGER NOT NULL CHECK (round_no BETWEEN 1 AND 4),
    tariff_version INTEGER NOT NULL CHECK (tariff_version IN (1, 3)),
    carbon_cap_kg NUMERIC(12, 3),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (seed, round_no)
);

CREATE TABLE IF NOT EXISTS loadshift.schedule_slots (
    run_id        BIGINT NOT NULL
                  REFERENCES loadshift.scenario_runs (run_id)
                  ON DELETE CASCADE,
    slot          INTEGER NOT NULL CHECK (slot BETWEEN 0 AND 95),
    grid_kw       NUMERIC(12, 6) NOT NULL,
    pv_used_kw    NUMERIC(12, 6) NOT NULL,
    charge_kw     NUMERIC(12, 6) NOT NULL,
    discharge_kw  NUMERIC(12, 6) NOT NULL,
    dr_kw         NUMERIC(12, 6) NOT NULL,
    unserved_kw   NUMERIC(12, 6) NOT NULL,
    reserve_kw    NUMERIC(12, 6) NOT NULL,
    soc           NUMERIC(9, 6) NOT NULL CHECK (soc BETWEEN 0 AND 1),
    PRIMARY KEY (run_id, slot)
);

CREATE TABLE IF NOT EXISTS loadshift.settlements (
    run_id            BIGINT PRIMARY KEY
                      REFERENCES loadshift.scenario_runs (run_id)
                      ON DELETE CASCADE,
    energy_cost       NUMERIC(14, 6) NOT NULL,
    dr_payment        NUMERIC(14, 6) NOT NULL,
    degradation_cost  NUMERIC(14, 6) NOT NULL,
    unserved_kwh      NUMERIC(14, 6) NOT NULL,
    unserved_cost     NUMERIC(14, 6) NOT NULL,
    peak_grid_kw      NUMERIC(12, 6) NOT NULL,
    demand_charge     NUMERIC(14, 6) NOT NULL,
    grid_kwh          NUMERIC(14, 6) NOT NULL,
    carbon_kg         NUMERIC(14, 6) NOT NULL,
    total_cost        NUMERIC(14, 6) NOT NULL,
    schedule_hash     CHAR(64) NOT NULL
);

CREATE TABLE IF NOT EXISTS loadshift.snapshots (
    snapshot_id       BIGSERIAL PRIMARY KEY,
    run_id            BIGINT NOT NULL
                      REFERENCES loadshift.scenario_runs (run_id)
                      ON DELETE CASCADE,
    upto_slot         INTEGER NOT NULL CHECK (upto_slot BETWEEN 1 AND 96),
    soc_at_snapshot   NUMERIC(9, 6) NOT NULL,
    prefix_hash       CHAR(64) NOT NULL,
    full_hash         CHAR(64) NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (run_id, upto_slot)
);

CREATE INDEX IF NOT EXISTS schedule_slots_grid_idx
    ON loadshift.schedule_slots (grid_kw DESC);

CREATE INDEX IF NOT EXISTS snapshots_run_idx
    ON loadshift.snapshots (run_id, upto_slot);

INSERT INTO loadshift.scenario_runs (seed, round_no, tariff_version, carbon_cap_kg)
VALUES (7, 1, 1, NULL), (7, 2, 1, NULL), (7, 3, 3, NULL), (7, 4, 3, 1000.000)
ON CONFLICT (seed, round_no) DO NOTHING;
