#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[1/3] Building isolated execution sandbox images..."
docker build -t forgeot-python-sandbox:latest ./execution/python
docker build -t forgeot-linux-lab:latest ./execution/linux
docker build -t forgeot-edge-agent:latest ./edge-agent

echo "[2/3] Deploying ForgeOT platform via Docker Compose..."
cd infrastructure/docker
docker compose up -d --build

echo "[3/3] Waiting for backend healthcheck..."
for i in $(seq 1 30); do
  if curl --noproxy '*' -fsS http://127.0.0.1:8100/health >/dev/null 2>&1; then
    echo "ForgeOT is healthy!"
    echo "Frontend UI:  http://127.0.0.1:3000"
    echo "Backend API:  http://127.0.0.1:8100/docs"
    echo "Prometheus:   http://127.0.0.1:9091"
    exit 0
  fi
  sleep 2
done

echo "Backend did not become healthy in time" >&2
exit 1
