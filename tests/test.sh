#!/usr/bin/env bash
# Run the full suite offline. Live integration checks skip unless
# REQUIRE_LIVE_INFRA=1 or PGHOST is set, as in compose verify.
set -eu
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
exec python3 -B -m unittest discover -s tests -v
