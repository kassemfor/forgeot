# TOOLS.md — Tool & Environment Policy

- **Python Runtime**: Python 3.13 (`uv` / `venv`), FastAPI + SQLAlchemy 2.x async + PyModbus 3.16.3 (`SimDevice`/`SimData`) + PySerial 3.5.
- **Frontend Toolchain**: Node 22 / Next.js / TypeScript / Tailwind CSS / Monaco Editor / `@xyflow/react` / `@xterm/xterm`.
- **Container & Execution Isolation**: Docker Engine (`29.10.1`) used exclusively by the trusted control plane / execution worker to spawn non-root `forgeot-python-sandbox` and `forgeot-linux-lab` (`ubuntu:24.04`) containers. User workspaces never receive `/var/run/docker.sock`.
- **Virtual Serial Ports**: OS PTY pairs (`pty.openpty()`) bridged asynchronously for real Modbus RTU framing & CRC validation without requiring root kernel modules.
- **Testing Tools**: `pytest` + `httpx` + `websockets` + `playwright` (`chromium-1255`).
- **Port Allocation Policy** (host-conflict-safe):
  - Frontend: `3000` (or `3100` fallback)
  - Backend API: `8100`
  - PostgreSQL: `5442`
  - Redis: `6390`
  - Prometheus: `9091`
  - Grafana: `3001`
  - Virtual Factory Modbus TCP Simulators: `15100-15299` (configurable per device)
