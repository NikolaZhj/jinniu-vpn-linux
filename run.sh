#!/usr/bin/env bash
# Launcher for the 金牛加速器 Linux ARM64 desktop client.
set -euo pipefail
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"
export PYTHONPATH="$APP_DIR${PYTHONPATH:+:$PYTHONPATH}"
exec python3 -m jinniu_app "$@"