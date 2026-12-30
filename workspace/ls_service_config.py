# SPDX-License-Identifier: MIT
"""Runtime configuration for the dispatch service stack.

The pure scheduler contract needs no environment at all. The
operator stack around it reads connection settings from process
environment variables: PGHOST and friends for Postgres, REDIS_HOST
and friends for the cache, and API_HOST with API_PORT for the HTTP
listener. REQUIRE_LIVE_INFRA marks a run where the database and
cache must really answer, as in the compose verify service.
"""

import os


def _int_value(raw, fallback):
    try:
        return int(raw)
    except (TypeError, ValueError):
        return fallback


class ServiceConfig:
    """Connection settings for database, cache, and HTTP layers."""

    def __init__(self, pg_host="", pg_port=5432, pg_database="loadshift",
                 pg_user="loadshift", pg_password="",
                 redis_host="", redis_port=6379, redis_db=0,
                 redis_password="", api_host="0.0.0.0", api_port=8080,
                 require_live_infra=False, cache_ttl_seconds=3600):
        self.pg_host = pg_host
        self.pg_port = int(pg_port)
        self.pg_database = pg_database
        self.pg_user = pg_user
        self.pg_password = pg_password
        self.redis_host = redis_host
        self.redis_port = int(redis_port)
        self.redis_db = int(redis_db)
        self.redis_password = redis_password
        self.api_host = api_host
        self.api_port = int(api_port)
        self.require_live_infra = bool(require_live_infra)
        self.cache_ttl_seconds = int(cache_ttl_seconds)

    @classmethod
    def from_environ(cls, environ=None):
        env = os.environ if environ is None else environ
        return cls(
            pg_host=env.get("PGHOST", ""),
            pg_port=_int_value(env.get("PGPORT"), 5432),
            pg_database=env.get("PGDATABASE", "loadshift"),
            pg_user=env.get("PGUSER", "loadshift"),
            pg_password=env.get("PGPASSWORD", ""),
            redis_host=env.get("REDIS_HOST", ""),
            redis_port=_int_value(env.get("REDIS_PORT"), 6379),
            redis_db=_int_value(env.get("REDIS_DB"), 0),
            redis_password=env.get("REDIS_PASSWORD", ""),
            api_host=env.get("API_HOST", "0.0.0.0"),
            api_port=_int_value(env.get("API_PORT"), 8080),
            require_live_infra=env.get("REQUIRE_LIVE_INFRA") == "1",
            cache_ttl_seconds=_int_value(
                env.get("CACHE_TTL_SECONDS"), 3600),
        )

    def postgres_parts(self):
        """Return pg8000 connection parts, or None when unset."""
        if not self.pg_host:
            return None
        return {
            "host": self.pg_host,
            "port": self.pg_port,
            "database": self.pg_database,
            "user": self.pg_user,
            "password": self.pg_password,
        }

    def redis_parts(self):
        """Return redis-py connection parts, or None when unset."""
        if not self.redis_host:
            return None
        return {
            "host": self.redis_host,
            "port": self.redis_port,
            "db": self.redis_db,
            "password": self.redis_password or None,
        }

    @property
    def database_configured(self):
        return bool(self.pg_host)

    @property
    def cache_configured(self):
        return bool(self.redis_host)

    def describe(self):
        """Sanitized summary safe to print in logs and health."""
        return {
            "database_configured": self.database_configured,
            "database_host": self.pg_host or None,
            "database_name": self.pg_database if self.pg_host else None,
            "database_user": self.pg_user if self.pg_host else None,
            "cache_configured": self.cache_configured,
            "cache_host": self.redis_host or None,
            "cache_db": self.redis_db if self.redis_host else None,
            "api_host": self.api_host,
            "api_port": self.api_port,
            "require_live_infra": self.require_live_infra,
            "cache_ttl_seconds": self.cache_ttl_seconds,
        }


def config_from_environ(environ=None):
    """Build a ServiceConfig from a mapping or the process env."""
    return ServiceConfig.from_environ(environ)
