# ForgeOT API Documentation (`docs/API_DOCUMENTATION.md`)

Interactive OpenAPI 3.1 specification is served dynamically at `/docs` and `/openapi.json` on the backend (`http://127.0.0.1:8100/docs`).

## Endpoint Groups (`/api/v1`)
- **Auth & Orgs (`/auth/*`, `/orgs/*`, `/admin/roles`)**: Registration, JWT login/refresh/logout (with JTI revocation), org creation, invitations, RBAC role management, immutable audit logs.
- **Command Center (`/command-center/overview`)**: Real-time counts of active projects, running Linux/Python labs, devices, factories, Modbus frames, tasks, defects, alarms, and test runs.
- **Projects & Docs (`/projects/*`)**: Project lifecycle, memberships, requirements registry, Markdown technical documentation.
- **Python Studio (`/python-workspaces/*`)**: Template provisioning, file CRUD (traversal-guarded), Dulwich Git branch/commit/status, isolated Docker execution (`run`, `pytest`, `debug_trace`, `pip_install`).
- **Linux Laboratory (`/linux-workspaces/*`, `WS /ws/linux/{id}/terminal`)**: Ubuntu 24.04 container lifecycle (`start`, `stop`, `restart`, `snapshot`, `remove`), command execution, OS inspection, interactive PTY terminal WebSocket, guided lab verification.
- **Network Studio (`/projects/{id}/networks`, `/networks/{id}/*`)**: Topology CRUD, IPv4/CIDR/VLAN/IEC 62443 validation, firewall path tracing, live TCP/UDP/DNS probes, Containerlab `.clab.yml` export.
- **Modbus & RS-485 (`/projects/{id}/modbus/*`, `/modbus/tools/*`)**: Start/stop simulated servers, execute TCP/RTU reads & writes, hex frame log queries, CSV/JSON register import/export, 0-based/1-based converter, CRC-16 calculator.
- **Virtual Factory (`/projects/{id}/factories`, `/factories/{id}/*`, `WS /ws/factory/{id}`)**: Scenario provisioning, simulation controls (`start`, `pause`, `step`, `reset`, `speed`), fault injection & recovery, time-series telemetry & alarm streams.
- **Device Inventory & Safety (`/projects/{id}/devices`, `/devices/{id}/*`, `/write-approvals/*`)**: Unified simulated vs physical adapter reads/writes, safety policy configuration, 4-factor physical write approval workflow.
- **Architecture & Tasks (`/projects/{id}/architecture/*`, `/adrs/*`, `/tasks/*`, `/reviews/*`, `/traceability`)**: Diagrams + DSL/Mermaid, versioned ADRs, 10-level component hierarchy, human-approved Python scaffold generation, skills matrix allocation, code reviews, 8-stage traceability.
- **GitHub & AI (`/projects/{id}/github/*`, `/ai/assist`, `/orgs/{id}/ai/config`)**: Encrypted PAT backend-only GitHub sync + test double, multi-provider redacted project-aware AI assistant.
- **Edge Gateway (`/projects/{id}/edge-agents`, `/edge-agent/*`)**: Outbound enrollment (X.509 mTLS CA issuance), signed config delivery, heartbeat, buffered telemetry ingestion, command polling, emergency revocation.
