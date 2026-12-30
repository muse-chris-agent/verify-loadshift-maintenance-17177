# SPDX-License-Identifier: MIT
"""Site configuration schemas and version migration.

Schema version 1 described the original two unit storage plant:
capacity, charge and discharge ratings, starting state of charge,
and the tariff version. Version 3 added conversion efficiencies,
the grid ramp limit, spinning reserve and demand response terms,
settlement rates, the carbon factor, and fleet sizes. Site files
in the field still carry version 1 documents, so migration runs
on every load.
"""

_V1_FIELDS = (
    "version", "capacity_kwh", "max_charge_kw", "max_discharge_kw",
    "initial_soc", "tariff_version",
)

def default_config(version=3):
    """Return a fresh config dict at the requested schema version."""
    if version == 1:
        return {
            "version": 1,
            "capacity_kwh": 190.0,
            "max_charge_kw": 55.0,
            "max_discharge_kw": 55.0,
            "initial_soc": 0.50,
            "tariff_version": 1,
        }
    if version == 3:
        return {
            "version": 3,
            "capacity_kwh": 190.0,
            "max_charge_kw": 55.0,
            "max_discharge_kw": 55.0,
            "initial_soc": 0.50,
            "tariff_version": 3,
            "eta_charge": 0.95,
            "eta_discharge": 0.95,
            "ramp_kw_per_slot": 80.0,
            "reserve_frac": 0.10,
            "dr_max_kw": 20.0,
            "dr_price_per_kwh": 0.08,
            "demand_rate_per_kw": 0.35,
            "degradation_per_kwh": 0.01,
            "unserved_penalty_per_kwh": 2.50,
            "carbon_factor_kg_per_kwh": 0.55,
            "storage_units": 2,
            "fleet_ev_count": 40,
        }
    raise ValueError("E_MIGRATION: unknown config version %r" % (version,))

def known_fields(version=3):
    """Return the field names defined by one schema version."""
    return tuple(default_config(version).keys())

def migrate_config(config):
    """Bring a site config up to the current schema version.

    Fields already present on the document carry over untouched,
    including site specific annotations the schema does not define.
    Fields the document predates are filled from the current
    defaults so downstream modules can read every rate directly.
    The input document is left unchanged.
    """
    migrated = dict(config)
    for key, value in default_config(3).items():
        if key not in migrated:
            migrated[key] = value
    migrated["version"] = 3
    return migrated

def config_summary(config):
    """Return a compact operator summary of a migrated config."""
    cfg = migrate_config(config)
    return {
        "version": cfg["version"],
        "capacity_kwh": cfg["capacity_kwh"],
        "charge_rating_kw": cfg["max_charge_kw"],
        "discharge_rating_kw": cfg["max_discharge_kw"],
        "tariff_version": cfg["tariff_version"],
        "reserve_frac": cfg["reserve_frac"],
        "dr_max_kw": cfg["dr_max_kw"],
        "storage_units": cfg["storage_units"],
        "fleet_ev_count": cfg["fleet_ev_count"],
    }

def config_differences(left, right):
    """Return field by field differences between two configs."""
    diff = {}
    for key in sorted(set(left) | set(right)):
        if left.get(key) != right.get(key):
            diff[key] = (left.get(key), right.get(key))
    return diff

def with_overrides(config, **overrides):
    """Return a migrated copy with selected fields overridden."""
    cfg = migrate_config(config)
    cfg.update(overrides)
    return cfg

def round_trip_hours(config):
    """Return hours to swing the usable band at full discharge."""
    cfg = migrate_config(config)
    usable = cfg["capacity_kwh"] * 0.85
    return usable / cfg["max_discharge_kw"]
