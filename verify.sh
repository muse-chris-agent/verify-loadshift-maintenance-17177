#!/usr/bin/env bash
# Top level offline verification: delegates to qa_artifacts/verify_all.sh.
set -eu
cd "$(dirname "$0")"
exec bash qa_artifacts/verify_all.sh
