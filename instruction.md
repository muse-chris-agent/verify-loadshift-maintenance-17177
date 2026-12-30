# Microgrid load shifting: four rounds of maintained evolution

You maintain the `workspace/` package, a scheduler for a microgrid with
96 fifteen-minute slots, 2 storage units (aggregated into one capacity
and one power rating in the config), 1 photovoltaic array, 3 load
classes folded into one load profile, and, from round 3, a fleet of
40 EVs. Requirements arrived in four rounds. Each round layers new
rules on the same state; later rounds must not quietly break earlier
invariants. Everything is offline and deterministic: synthetic seeded
data only, Python standard library only, no network, no clock, no
unseeded randomness.

Edit only files under `workspace/`. The package splits along
operational lines: `loadshift.py` is the facade, with tariff
calendars, config schemas, scenario generation, the storage model,
reserve sizing, feasibility checks, the settlement ledger, dispatch
planning, and schedule snapshots in `ls_*.py` modules beside it.
The verifier imports the facade and recomputes every invariant and
every settlement figure from the schedule you return. Self-reported
totals are not trusted. The compose stack also carries Postgres and
Redis services for operator side persistence; the solve container
itself runs offline with only the workspace mounted.

## Rounds

1. R1 peak shaving and storage arbitrage: load and PV forecasts,
   time-of-use tariff v1, charge cheap, discharge at peak, shave the
   grid peak.
2. R2 demand response and spinning reserve: a DR window (slots
   68-83) where load may be reduced up to `dr_max_kw` for a payment,
   and spinning reserve of `reserve_frac` times peak load (load + EV)
   owed in every non-island slot. Reserve must not be double counted
   against committed discharge: reserve in a slot may not exceed
   discharge headroom (`max_discharge_kw - discharge_kw`) plus DR
   headroom (`dr_max_kw - dr_kw`, inside the window only), and the
   stored energy above the SOC floor must cover reserve for one slot.
3. R3 tariff and feeder change: tariff table v3 (new prices and a
   wider peak window), feeder derated to 128 kW in slots 64-87, fleet
   EV load in slots 68-91, and config schema v3. `migrate_config`
   upgrades v1 to v3 idempotently (see below).
4. R4 carbon and islanding: total grid carbon may not exceed the
   scenario cap, and slots 60-63 are islanded (grid must be 0;
   unserved load is allowed only there, at a penalty). The round 1
   entry point `optimize_v1(scenario)` must keep working on every
   round's scenario.

## Public interface

Constants: `SLOTS=96`, `DT_HOURS=0.25`, `SOC_MIN=0.10`,
`SOC_MAX=0.95`, `BALANCE_TOL=1e-6`, and `REASON_CODES` holding
exactly `E_BALANCE, E_SOC, E_RAMP, E_FEEDER, E_RESERVE, E_CARBON,
E_MIGRATION`.

- `tariff_table(version)` returns 96 prices. V1 is off-peak 0.08,
  shoulder 0.16, peak 0.32 in slots 68-83. V3 is 0.07 / 0.18 / 0.38
  with peak in slots 64-87. Shoulder hours are 07-17 and 21-23
  outside the peak window; other slots are off-peak. Unknown versions
  raise `ValueError` mentioning `E_MIGRATION`.
- `default_config(version=3)` returns the schema defaults. V1 holds
  `version, capacity_kwh=190, max_charge_kw=55, max_discharge_kw=55,
  initial_soc=0.50, tariff_version=1`. V3 adds `tariff_version=3,
  eta_charge=0.95, eta_discharge=0.95, ramp_kw_per_slot=80,
  reserve_frac=0.10, dr_max_kw=20, dr_price_per_kwh=0.08,
  demand_rate_per_kw=0.35, degradation_per_kwh=0.01,
  unserved_penalty_per_kwh=2.50, carbon_factor_kg_per_kwh=0.55,
  storage_units=2, fleet_ev_count=40`. Unknown versions raise
  `ValueError` mentioning `E_MIGRATION`.
- `migrate_config(config)` returns a new v3 dict and never mutates
  its input. Missing v3 fields take the defaults above; fields already
  present (including unknown fields) are preserved. Migrating a v1
  config upgrades `tariff_version` to 3; an explicit `tariff_version`
  in a v3 config is kept. Running migration twice gives the same
  result as once. A non-dict, an unsupported version, a non-positive
  capacity or power rating, an `initial_soc` outside 0..1, or an
  unknown `tariff_version` raises `ValueError` mentioning
  `E_MIGRATION`. A missing `version` counts as unsupported; fields
  missing from a v1 config take the v3 defaults.
- `generate_scenario(seed=7, round_no=4)` returns the deterministic
  scenario dict: `seed, round, slots, load_kw, pv_kw, ev_kw,
  feeder_cap_kw, dr_window, island_slots, carbon_cap_kg,
  tariff_version, storage_units, fleet_ev_count`. The shipped code already
  implements this generator; keep its output identical so cross-round
  regressions stay explainable. Round layering: R1 has no EV, no DR
  window, no island, no carbon cap, tariff v1, feeder 200 kW
  everywhere; R2 adds the DR window; R3 adds EV load, the derated
  feeder, and tariff v3; R4 adds island slots 60-63 and a carbon cap
  of 1000 kg.
- `required_reserve_kw(scenario, config)` returns 0 for round 1 and
  `reserve_frac * max(load_kw + ev_kw)` otherwise. The config passed
  here is already migrated.
- `validate_schedule(scenario, config, schedule)` returns a list of
  violations, empty when feasible. Each violation is a dict with
  `code` (one of the reason codes), `slot` (0-95, or -1 for
  whole-horizon rules), and `detail`. It must check, recomputing from
  the schedule alone:
  - every schedule field (below) holds exactly 96 values, else
    `E_BALANCE` at slot -1;
  - power balance per slot within 1e-6 kW:
    `grid + pv_used + discharge + dr + unserved = load + ev + charge`,
    else `E_BALANCE`; negative grid or PV, PV used above forecast,
    and unserved load outside island slots are also `E_BALANCE`;
  - charge and discharge never both positive in a slot, neither above
    its rating, SOC follows
    `soc[t] = soc[t-1] + (charge*eta_charge - discharge/eta_discharge)
    * 0.25 / capacity_kwh` starting from `initial_soc` (tolerance
    1e-6), and SOC stays within 10% to 95%; violations are `E_SOC`;
  - grid ramp between adjacent slots within `ramp_kw_per_slot`, else
    `E_RAMP`;
  - grid within the (possibly derated) feeder cap, and grid exactly
    0 in island slots, else `E_FEEDER`;
  - DR only inside the window and within `dr_max_kw`; reserve at
    least the required level in non-island slots, never double
    counted against discharge or DR headroom, backed by stored
    energy above the SOC floor for one slot under the formula in
    round 2 above, and exactly 0 in island slots; violations are
    `E_RESERVE`. Negative charge or discharge is `E_SOC`, negative
    DR or reserve is `E_RESERVE`, and negative unserved is
    `E_BALANCE`;
  - total carbon `sum(grid) * 0.25 * carbon_factor` within the cap
    when the scenario has one, else `E_CARBON` at slot -1.
- `settle(scenario, config, schedule)` recomputes and returns a dict
  with `energy_cost` (grid energy at the scenario tariff),
  `dr_payment`, `degradation_cost` (charge + discharge throughput),
  `unserved_kwh`, `unserved_cost`, `peak_grid_kw`, `demand_charge`
  (peak grid times the demand rate), `grid_kwh`, `carbon_kg`, and
  `total_cost` as the sum of energy, DR payment, degradation,
  unserved cost, and demand charge. Values are rounded to 6 decimals.
  `schedule_cost` returns the total.
- `optimize(scenario, config=None)` returns a feasible schedule (see
  below) for any round and seed, minimizing settlement cost well
  enough to beat the verifier's cost bounds. With no config it uses
  the v3 defaults; a v1 config is migrated first. It raises
  `ValueError` when no feasible schedule exists.
- `optimize_v1(scenario)` is the round 1 entry point: same return
  shape, feasible on all four rounds.
- `schedule_hash(schedule)` is a stable SHA-256 over the schedule
  fields rounded to 9 decimals; a 0.001 kW change in any value must
  change the hash.
- `make_checkpoint(scenario, config, schedule, upto_slot)` with
  `1 <= upto_slot <= 96` (else `ValueError`) returns a dict with
  `seed, round, upto_slot, soc_at_checkpoint` (SOC at the last prefix
  slot), `prefix` (each field truncated to `upto_slot`), a
  `prefix_hash`, and the `full_hash` of the whole schedule.
- `resume_schedule(checkpoint, scenario, config=None)` returns the
  full schedule, hash-identical to an uninterrupted `optimize` run.
  It raises `ValueError` when the checkpoint seed or round does not
  match the scenario, or when the checkpoint prefix or full hash
  drifts from the replayed schedule. Silent drift is a failure.

## Schedule shape

A schedule is a dict of eight lists of 96 floats: `grid_kw`,
`pv_used_kw`, `charge_kw`, `discharge_kw`, `dr_kw`, `unserved_kw`,
`reserve_kw`, and `soc` (end-of-slot state of charge as a fraction).
Reserve reported in island slots is 0. All values are computed from
the scenario at call time; a fixed memorized schedule fails on other
seeds and rounds.

## Acceptance behavior

The verifier checks, among other things: feasible schedules on all
four rounds and on a second seed; each invariant rejected with its
reason code when broken in isolation; migration defaults, preservation,
idempotence, and error codes; checkpoint resume hash identity and
drift rejection; settlement recomputed figure by figure; tariff,
scenario, and reserve arithmetic; peak shaving and arbitrage
direction (charging at cheaper average tariff than discharging); and
total cost under a bound per round (seed 7: R1 at most 330, R2 at
most 315, R3 at most 415, R4 at most 455). Two independent reference
strategies pass these bounds with a few percent to spare, so any
sound optimizer (dynamic programming, greedy with repair and local
search, or similar) is acceptable. Runtime per `optimize` call should
stay in seconds, not minutes.
