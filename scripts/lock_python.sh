#!/usr/bin/env bash
# Run from the repository root with uv 0.14.0 and Python 3.14 on Linux.
set -euo pipefail
for input in api/requirements.in api_diagnostics/requirements{,-collector}.in \
    slackbot/requirements.in speedtest/requirements.in scripts/requirements-dev.in; do
  uv pip compile --python-version 3.14 --only-binary :all: --upgrade \
    --generate-hashes --no-emit-index-url --no-progress --quiet \
    --output-file "${input%.in}.txt" "$input"
done
