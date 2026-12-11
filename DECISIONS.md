# DECISIONS.md — Architectural Decision Log

Summary index of core Architecture Decision Records (full ADRs under `docs/adr/`):

| ADR | Title | Status | Summary |
|---|---|---|---|
| ADR-001 | Modular Monolith Backend on FastAPI + PostgreSQL | Accepted | Adopt Python 3.13 + FastAPI modular monolith with strict domain service boundaries (`services/*`), async SQLAlchemy 2.x, PostgreSQL 17, and Redis 7 instead of premature microservices. |
| ADR-002 | PyModbus 3.16 SimDevice + PTY Virtual Serial for Protocol Engine | Accepted | Use `pymodbus>=3.16` BSD-3-Clause `SimDevice`/`SimData` API (avoiding deprecated `ModbusSlaveContext`) paired with OS `pty.openpty()` serial bridges for genuine Modbus TCP and RTU framing/CRC diagnostics. |
| ADR-003 | Hardened Execution Service Without Host Docker Socket in Workspaces | Accepted | Isolate untrusted Python runs and Ubuntu Linux Labs in dedicated non-root Docker containers managed solely by the backend execution orchestrator; never mount `/var/run/docker.sock` inside user workspaces. |
| ADR-004 | Permissive Open-Source Reuse Policy (Avoid AGPL/GPL Core Contamination) | Accepted | Adopt MIT/BSD/Apache-2.0 libraries (`monaco-editor`, `@xyflow/react`, `xterm.js`, `pymodbus`, `pyserial`, `dulwich` Apache-2.0, `fastapi`); reject AGPL-3.0 (`makeplane/plane`, `drawdb`, `grafana` source embedding) and archived GPL (`OpenPLC_v3`) in core code. |
| ADR-005 | Outbound-Only mTLS Edge Agent with Read-Only Default OT Safety | Accepted | Enforce outbound authenticated connections from `edge-agent` to ForgeOT control plane with internal CA mTLS certs, signed configs, SQLite offline buffering, register allowlists, and human-approved physical write gates. |
| ADR-006 | Multi-Provider AI Assistant with Local Deterministic Fallback & Secret Redaction | Accepted | Support OpenAI, Anthropic, Ollama, and an offline deterministic engineering provider; redact credentials before logging/sending and block autonomous execution of AI commands on live hardware. |
