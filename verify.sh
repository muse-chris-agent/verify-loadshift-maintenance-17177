#!/usr/bin/env bash
# Top level offline verification: delegates to qa_artifacts/verify_all.sh.
# Live verification runs through docker compose run --rm verify.
set -eu
cd "$(dirname "$0")"
exec bash qa_artifacts/verify_all.sh
