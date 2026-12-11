# ADR-001: Modular Monolith Backend on FastAPI + PostgreSQL

- **Status:** Accepted
- **Date:** 2026-12-11
- **Context:** ForgeOT spans 15 interconnected engineering domains (workspaces, Linux labs, networks, Modbus, virtual factory, architecture intelligence, task management, AI, edge gateways) that share a strict cross-module project and traceability spine.
- **Decision:** Build a Python 3.13 + FastAPI modular monolith (`backend/app/services/*`) backed by PostgreSQL 17 and Redis 7, while keeping `edge-agent/` and execution containers cleanly decoupled.
- **Alternatives Considered:** Premature microservices (high operational/network overhead, cross-DB traceability joins); Django monolith (weaker native asyncio for concurrent Modbus TCP/RTU + WebSockets).
- **Consequences:** Single transactional PostgreSQL database ensures strict foreign-key traceability across requirements, devices, tasks, and tests; clean service boundaries permit future extraction of simulation or execution workers if scale demands.
