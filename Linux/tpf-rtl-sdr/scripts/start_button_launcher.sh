#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .runtime
exec /usr/bin/python3 -u scripts/launcher_gpio.py >>.runtime/launcher.log 2>&1
