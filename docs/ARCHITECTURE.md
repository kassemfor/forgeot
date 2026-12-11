# ForgeOT System & Integration Architecture (`docs/ARCHITECTURE.md`)

## 1. Architectural Style
ForgeOT is implemented as a **Modular Monolith** backed by FastAPI (Python 3.13), PostgreSQL 17, and Redis 7, paired with a Next.js / TypeScript workbench frontend, isolated Docker execution containers, an embedded industrial protocol & physics engine, and an independently deployable Edge Agent.

```mermaid
flowchart TB
  Browser["Next.js Workbench (Monaco + React Flow + xterm.js)"] -->|"HTTPS / WSS"| FastAPI["FastAPI Modular Monolith"]
  FastAPI --> Auth["Identity, Org Isolation & RBAC"]
  FastAPI --> Proj["Projects & Requirements"]
  FastAPI --> Arch["Architecture-to-Dev Engine & Traceability"]
  FastAPI --> Tasks["Backlog, Skills Matrix & Reviews"]
  FastAPI --> Net["Network Policy & Diagnostics"]
  FastAPI --> Proto["PyModbus 3.16 TCP/RTU + PySerial"]
  FastAPI --> Sim["Virtual Factory Physics Engine"]
  FastAPI --> Exec["Container Execution Orchestrator"]
  FastAPI --> AI["AI Assistant + Secret Redaction"]
  FastAPI --> EdgeCP["Edge Gateway Control Plane & CA"]

  Exec -->|"Restricted Docker API"| PyBox["Python Sandbox Container"]
  Exec -->|"Restricted Docker PTY"| LinuxBox["Ubuntu 24.04 Linux Lab"]
  PyBox <-->|"Real Modbus TCP/RTU"| Proto
  Sim <--> Proto
  EdgeCP <-->|"Outbound mTLS + Signed Config"| EdgeAgent["ForgeOT Edge Agent"]
  EdgeAgent <-->|"Allowlisted Modbus TCP / RS-485"| PhysicalOT["Physical PLCs / RTUs"]
```

## 2. Module Boundaries (`backend/app/services/`)
| Domain Service | Responsibility | Storage & Integrations |
|---|---|---|
| `project_management` | Organizations, memberships, projects, requirements, unified dashboard KPIs | PostgreSQL (`organizations`, `projects`, `requirements`) |
| `python_studio` | Project file tree, templates, pure-Python Git (`dulwich`), isolated Python execution | Project workspace volume + Docker `forgeot-python-sandbox` |
| `linux_lab` | Ubuntu 24.04 container lifecycle (create/start/stop/restart/snapshot/remove), PTY WS stream, guided labs | Docker `forgeot-linux-lab` |
| `network_studio` | Topology nodes/links (physical vs logical), IPv4 CIDR/VLAN/firewall validation, live TCP/UDP/DNS probes, Containerlab YAML export | PostgreSQL (`network_topologies`) + OS sockets |
| `protocol_engine` | Real `pymodbus 3.16.3` `SimDevice` TCP servers, RTU serial servers over `pty.openpty()` pairs, client workbench, hex frame trace, register decoder | Memory `SimCore` + PostgreSQL (`modbus_configs`, `comm_logs`) |
| `simulation_engine` | Process physics loop (pumps, tanks, valves, motors, heaters, coolers, sensors), 3 factory scenarios, fault injection & recovery | PostgreSQL (`factory_scenarios`, `devices`, `alarms`) + WS `/ws/factory/{project_id}` |
| `telemetry_engine` | High-frequency time-series recording, retention/downsampling, Prometheus metrics | PostgreSQL (`telemetry_points` + optional Timescale hypertable) |
| `device_management` | Pluggable `DeviceAdapter` (`SimulatedDeviceAdapter`, `EdgeHardwareAdapter`), device inventory, read-only default & write approval gates | PostgreSQL (`devices`, `write_approvals`) |
| `architecture_engine` | C4/UML/Deployment/DataFlow graph & DSL, ADRs, 10-level decomposition, human-approved Python scaffold generator | PostgreSQL (`architecture_diagrams`, `adrs`, `arch_components`) |
| `task_engine` | Auto backlog generation, 11-skill developer matrix, workload allocation, code reviews, defect tracking, 8-stage traceability | PostgreSQL (`tasks`, `skill_profiles`, `code_reviews`, `traceability_links`) |
| `github_service` | Backend-only GitHub REST API integration (encrypted PATs) + deterministic test double for CI/testing | Encrypted org settings + `httpx` |
| `ai_engine` | Multi-provider LLM client (OpenAI, Anthropic, Ollama, Local Deterministic Engine), RAG project indexing, secret redaction, usage logs | PostgreSQL (`ai_logs`, `ai_configs`) |
| `edge_gateway` | Edge agent enrollment, internal X.509 CA & mTLS certs, HMAC-signed configs, command queue, telemetry ingestion, revocation | PostgreSQL (`edge_agents`, `edge_commands`) |

## 3. Data & Protocol Flows
1. **Simulation-to-Python Loop**: Virtual Factory physics updates `SimDevice` registers every tick -> Python code inside `forgeot-python-sandbox` or `forgeot-linux-lab` connects over TCP (`host.docker.internal:<port>` / Compose network) or bridged PTY serial -> `pymodbus` exchanges genuine Modbus ADUs -> `trace_packet` records TX/RX hex frames -> Telemetry Engine writes to PostgreSQL and pushes WebSocket frames to the browser.
2. **Architecture-to-Development Loop**: Principal Engineer models C4 components + ADRs -> Decomposition creates `Component` -> `Module` -> `Epic/Story/Task` -> Generator proposes Python package scaffold (human approval required) -> Team Lead allocates tasks via Developer Skills Matrix -> Developer implements in Python Studio / GitHub -> Tests run -> Traceability Matrix updates live.
3. **Hybrid Edge Loop**: Engineer promotes device binding from `SimulatedDeviceAdapter` to `EdgeHardwareAdapter` -> Edge Agent connects outbound over mTLS -> Config & allowlist signed by ForgeOT -> Read telemetry flows inbound -> Physical writes remain blocked by default until explicit RBAC role + register allowlist + operating limit check + operator approval pass.

## 4. Deployment Topologies
- **Local / On-Premises**: Single `docker compose up -d` launching `postgres`, `redis`, `backend`, `frontend`, `prometheus`, `grafana`, plus on-demand `forgeot-python-sandbox` and `forgeot-linux-lab` containers.
- **Hybrid OT/IT**: ForgeOT control plane runs on-premises or in private cloud; lightweight `forgeot-edge-agent` runs on an industrial Linux PC inside the OT DMZ using outbound-only mTLS.
- **Multi-Tenant SaaS Ready**: Every query and WebSocket channel filters strictly by `org_id` and user project membership (`organization_members`, `project_members`).
