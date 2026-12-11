# ForgeOT – Industrial Software, Network & OT Engineering Platform

**ForgeOT** is an integrated enterprise engineering workbench unifying Python software engineering, isolated Ubuntu Linux laboratories, OT/IT TCP/IP network design, Modbus TCP/RTU/RS-485 diagnostics, a coupled physics Virtual Industrial Factory, an Architecture-to-Development Intelligence Engine, an AI Engineering Assistant, and a secure outbound-only Edge Agent for physical industrial hardware.

## Architecture Overview
- **Frontend**: Next.js 15, React 19, TypeScript, Tailwind CSS, Monaco Editor, `@xyflow/react`, `@xterm/xterm`
- **Backend**: Python 3.13, FastAPI, SQLAlchemy 2.x Async, PostgreSQL 17, Redis 7, Alembic, PyModbus 3.16.3 (`SimDevice`/`SimData`), PySerial 3.5, Dulwich, Prometheus
- **Execution Isolation**: Non-root Docker sandboxes (`forgeot-python-sandbox`, `forgeot-linux-lab` on Ubuntu 24.04) orchestrated solely by the control plane (no Docker socket inside workspaces)
- **Edge Gateway**: Standalone outbound mTLS `forgeot-edge-agent` with SQLite offline buffer, HMAC-signed configs, read-only OT defaults, and human-approved physical write gates

## Quick Start (Docker Compose)
```bash
cp .env.example .env
# Build execution sandbox images first
docker build -t forgeot-python-sandbox:latest ./execution/python
docker build -t forgeot-linux-lab:latest ./execution/linux
# Launch full stack (PostgreSQL, Redis, FastAPI Backend, Next.js Frontend, Prometheus)
cd infrastructure/docker && docker compose up -d --build
```
Access the Workbench at **http://127.0.0.1:3000** (`admin@forgeot.local` / `ForgeOT!Admin2026` — change immediately in production).

## Documentation Index
- [GitHub Open-Source Research](docs/GITHUB_RESEARCH.md)
- [System Architecture](docs/ARCHITECTURE.md) & [ADRs](docs/adr/)
- [Database Architecture](docs/DATABASE.md)
- [Security & OT Cybersecurity](docs/SECURITY.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Development Guide](docs/DEVELOPMENT.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
- [Edge Gateway & Safety Guide](docs/EDGE_GATEWAY.md)
- [User Guide](docs/USER_GUIDE.md) & [Admin Guide](docs/ADMIN_GUIDE.md)
- [Test Strategy](docs/TEST_STRATEGY.md), [Test Results](docs/TEST_RESULTS.md), [Security Testing](docs/SECURITY_TESTING.md), [Hardware Validation](docs/HARDWARE_VALIDATION.md)
