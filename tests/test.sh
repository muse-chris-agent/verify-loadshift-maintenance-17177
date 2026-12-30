#!/usr/bin/env bash
# Run the full behavior suite offline with the standard library.
set -eu
cd "$(dirname "$0")/.."
exec python3 -m unittest discover -s tests -v
