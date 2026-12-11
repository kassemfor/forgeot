#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

source backend/.venv/bin/activate
unset HTTP_PROXY HTTPS_PROXY http_proxy https_proxy

echo "[1/2] Running backend unit, integration, security & performance tests..."
pytest -v tests/unit tests/integration tests/security tests/performance

echo "[2/2] Running Playwright E2E acceptance test against http://127.0.0.1:3000..."
FORGEOT_RUN_E2E=1 /opt/miniconda3/bin/pytest -v tests/e2e/test_ui_acceptance.py
