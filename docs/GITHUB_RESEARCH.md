# GitHub Open-Source Research & Reuse Evaluation (`docs/GITHUB_RESEARCH.md`)

**Date:** 2026-12-11  
**Scope:** Mandatory pre-implementation discovery across Categories A–G (30 open-source repositories inspected via GitHub API, web verification, license audit, and isolated compatibility testing in `/tmp/forgeot_probe`).

---

## Executive Summary

We evaluated **30 open-source repositories** spanning software IDEs, containerized Linux laboratories, industrial protocols, virtual factory/PLC simulation, network orchestration/visualization, architecture-to-development tooling, and operational telemetry.

### Core Adoption Strategy
- **Adopt & Integrate Permissive Foundations (MIT / BSD-3-Clause / Apache-2.0 / EDL-1.0)**:
  - **IDE & Terminal**: `microsoft/monaco-editor`, `suren-atoyan/monaco-react`, `xtermjs/xterm.js`, `jelmer/dulwich` (under Apache-2.0 branch of dual license).
  - **Industrial Protocols**: `pymodbus-dev/pymodbus` (`v3.16.3`), `pyserial/pyserial` (`v3.5`), `eclipse-paho/paho.mqtt.python` (`v2.2.0`), `eclipse-mosquitto/mosquitto` (optional broker), `FreeOpcUa/opcua-asyncio` (`v2.2.0`, isolated optional LGPL-3.0 plugin adapter).
  - **Topology & Diagramming**: `xyflow/xyflow` (`@xyflow/react`), `mermaid-js/mermaid`.
  - **Backend & Observability**: `fastapi/fastapi` (`0.167.0`), `Kludex/uvicorn`, `prometheus/prometheus`, `prometheus/client_python`, `open-telemetry/opentelemetry-python`.
- **Reject Copyleft / Archived / Conflicting Components from Core Embedding**:
  - `thiagoralves/OpenPLC_v3` (**Archived** & **GPL-3.0**) and `Autonomy-Logic/openplc-runtime` (**GPL-3.0**) -> incompatible with proprietary commercial distribution; replaced by a clean BSD/MIT-compatible `pymodbus` + physics digital twin engine (while supporting external OpenPLC connections as a standard Modbus TCP target).
  - `makeplane/plane`, `drawdb-io/drawdb`, `grafana/grafana` (**AGPL-3.0**) -> strong network copyleft prohibits direct source absorption into a commercial platform; Grafana is used strictly as an external sidecar container in `infrastructure/monitoring/`, while ForgeOT implements native C4/UML/Task UI components on MIT `@xyflow/react`.
  - `GNS3/gns3-server` & `serhmarch/ModbusTools` (**GPL-3.0**) -> cannot be embedded into ForgeOT backend; ForgeOT uses native network policy/probe engine + optional `srl-labs/containerlab` (BSD-3-Clause) export compatibility.
  - `engineer-man/piston` -> release artifacts stale (`2021-03-15`); ForgeOT uses direct hardened Docker Engine isolation with custom non-root quotas (`python:3.13-slim`) so sandbox containers can talk over private simulation bridges to project Virtual Factory devices.

---

## Detailed Repository Evaluation Matrix

### Category A: Software Development Environments

| # | Repository & URL | Purpose | Main Tech | License | Maturity & Stats | Maintenance | Security Considerations | Integration Difficulty | Decision | Reason |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | [`microsoft/monaco-editor`](https://github.com/microsoft/monaco-editor) | Browser code editor powering VS Code | TypeScript / JS | MIT | Very High (47,053 ★) | Active (`v0.58.0`, 2026-11-23) | Runs client-side; sanitize loaded workspace file paths server-side | Low | **Reuse (Adopt)** | Industry-standard editor with Python syntax, diagnostics, diff view, autocomplete |
| 2 | [`suren-atoyan/monaco-react`](https://github.com/suren-atoyan/monaco-react) | React wrapper for Monaco Editor | TypeScript / React | MIT | High (4,767 ★) | Active (pushed 2026-12-05) | Zero runtime server privilege; loads Monaco workers safely | Low | **Reuse (Adopt)** | Seamless Next.js/React integration without custom webpack loader hacks |
| 3 | [`coder/code-server`](https://github.com/coder/code-server) | Full VS Code in the browser | TypeScript / Node | MIT | Very High (80,065 ★) | Active (pushed 2026-12-11) | Heavy memory footprint (~500MB+/user) and broad extension surface | High | **Reject (Alternative Selected)** | Too heavy for multi-user embedded browser IDE panels; Monaco + custom execution sandbox gives tighter quota/RBAC control |
| 4 | [`jupyterlab/jupyterlab`](https://github.com/jupyterlab/jupyterlab) | Notebook & interactive Python IDE | TypeScript / Python | BSD-3-Clause | Very High (15,451 ★) | Active (pushed 2026-12-11) | Arbitrary kernel execution needs strict gateway isolation | High | **Reject** | Notebook paradigm fits data science better than modular industrial Python packages & Git PR workflows |
| 5 | [`engineer-man/piston`](https://github.com/engineer-man/piston) | Multi-language code execution sandbox | JS / C / Docker | MIT | Moderate (2,846 ★) | Slow (last release 2021-03-15, pushed 2026-07-31) | Designed for isolated one-shot snippets, lacks persistent project venvs & OT sim bridge | Medium | **Replace (Custom Hardened Sandbox)** | ForgeOT requires persistent multi-file project workspaces + real Modbus TCP/RTU network access to project Virtual Factory |
| 6 | [`xtermjs/xterm.js`](https://github.com/xtermjs/xterm.js) | Full-featured browser terminal emulator | TypeScript | MIT | Very High (21,418 ★) | Active (`6.0.0`, 2025-12-22) | Renders ANSI/PTY streams safely; escape sequence handling mature | Low | **Reuse (Adopt)** | Standard terminal frontend for Python console & Linux Lab interactive PTY |
| 7 | [`jelmer/dulwich`](https://github.com/jelmer/dulwich) | Pure-Python Git implementation | Python | Apache-2.0 OR GPL-2.0+ | High (2,309 ★) | Active (`1.2.22`, pushed 2026-12-09) | Avoids shelling out to `git` binary for core repo ops (reduces command injection) | Low | **Reuse (Adopt under Apache-2.0)** | Verified in `/tmp/forgeot_probe`; enables safe in-process repo init, commit, branch, diff inside project workspaces |
| 8 | [`gitpython-developers/GitPython`](https://github.com/gitpython-developers/GitPython) | Git CLI Python wrapper | Python | BSD-3-Clause | High (5,199 ★) | Active (pushed 2026-12-10) | Shells out to `git` executable; historical command-injection CVEs on untrusted URLs | Low | **Reject (Prefer Dulwich)** | `dulwich` eliminates subprocess git vulnerabilities and requires no git binary in backend runtime |

### Category B: Linux Environments & Administration

| # | Repository & URL | Purpose | Main Tech | License | Maturity & Stats | Maintenance | Security Considerations | Integration Difficulty | Decision | Reason |
|---|---|---|---|---|---|---|---|---|---|---|
| 9 | [`tsl0922/ttyd`](https://github.com/tsl0922/ttyd) | Share Linux terminal over WebSocket | C (`libwebsockets`) | MIT | Very High (12,727 ★) | Mature (`1.7.7`, pushed 2026-11-24) | Requires upstream auth proxy so unauthenticated WS ports aren't exposed | Medium | **Reference / Optional** | FastAPI native WebSocket->Docker PTY bridge removes extra daemon & enforces project RBAC directly per frame |
| 10 | [`butlerx/wetty`](https://github.com/butlerx/wetty) | Terminal over HTTP/HTTPS via Node/SSH | TypeScript | MIT | High (5,495 ★) | Active (pushed 2026-12-11) | Requires SSH daemon inside every lab container + credential forwarding | Medium | **Reject** | Direct FastAPI RBAC-gated PTY stream over `docker exec` avoids sharing SSH keys across web tier |
| 11 | [`docker/docker-py`](https://github.com/docker/docker-py) | Official Docker Engine Python SDK | Python | Apache-2.0 | Very High (7,220 ★) | Active (`7.2.0`, 2026-07-09) | **Critical**: Docker socket access must remain strictly inside trusted control plane, NEVER inside user containers | Low | **Reuse / Pattern** | Control plane orchestrates non-root containers (`ubuntu:24.04`, `python:3.13-slim`) with CPU/mem/PID/no-new-privs caps |
| 12 | [`cockpit-project/cockpit`](https://github.com/cockpit-project/cockpit) | Web-based Linux server admin UI | Python / C / JS | LGPL-2.1+ | Very High (15,504 ★) | Active (pushed 2026-12-11) | Designed for host OS systemd admin, not multi-tenant sandboxed lab containers | High | **Reject** | Too tightly coupled to host `systemd`/`polkit`; ForgeOT exposes curated Ubuntu lab telemetry & real PTY terminal |

### Category C: Industrial Protocols & Communications

| # | Repository & URL | Purpose | Main Tech | License | Maturity & Stats | Maintenance | Security Considerations | Integration Difficulty | Decision | Reason |
|---|---|---|---|---|---|---|---|---|---|---|
| 13 | [`pymodbus-dev/pymodbus`](https://github.com/pymodbus-dev/pymodbus) | Full async Modbus TCP/RTU/ASCII/TLS stack | Python | BSD-3-Clause | Very High (2,822 ★) | Very Active (`v3.16.3`, 2026-12-04) | Strict input/address bounds; v3.16 `SimDevice` avoids older datastore pitfalls | Low | **Reuse (Adopt Core)** | Probe-verified `v3.16.3` `SimDevice`/`SimData`/`SimAction`, `ModbusTcpServer`, `ModbusSerialServer`, `trace_packet` hex tracing |
| 14 | [`pyserial/pyserial`](https://github.com/pyserial/pyserial) | Cross-platform RS-232/RS-485 serial library | Python | BSD-3-Clause | Very High (3,609 ★) | Stable (`v3.5`, pushed 2026-05-19) | Validate device paths against allowlist (prevent arbitrary `/dev/*` access) | Low | **Reuse (Adopt Core)** | Essential for RS-485 diagnostics, Edge Agent physical serial ports, and PTY virtual serial bridges |
| 15 | [`sourceperl/pyModbusTCP`](https://github.com/sourceperl/pyModbusTCP) | Lightweight pure-Python Modbus TCP lib | Python | MIT | Moderate (346 ★) | Active (pushed 2026-12-07) | TCP only; lacks RTU framing & `SimDevice` hooks | Low | **Reject (Superseded by PyModbus)** | `pymodbus` covers both TCP and RTU with unified async architecture & raw frame tracing |
| 16 | [`FreeOpcUa/opcua-asyncio`](https://github.com/FreeOpcUa/opcua-asyncio) | Async OPC UA client/server for Python | Python | LGPL-3.0 | High (1,530 ★) | Active (`v2.2.0`, 2026-12-06) | Supports X.509 security policies; LGPL-3.0 requires clean dynamic library boundary | Medium | **Integrate (Optional Adapter)** | Probe-verified `v2.2.0`; integrated behind ForgeOT's pluggable `DeviceAdapter` interface |
| 17 | [`eclipse-paho/paho.mqtt.python`](https://github.com/eclipse-paho/paho.mqtt.python) | MQTT v3.1.1 / v5.0 Python client | Python | EPL-2.0 / EDL-1.0 | Very High (2,435 ★) | Active (`v2.2.0`, 2026-11-04) | TLS & username/password auth supported | Low | **Reuse (Adopt)** | Enables optional MQTT telemetry publishing from Virtual Factory & Edge Agent |
| 18 | [`eclipse-mosquitto/mosquitto`](https://github.com/eclipse-mosquitto/mosquitto) | Lightweight MQTT message broker | C | EPL-2.0 / EDL-1.0 | Very High (11,558 ★) | Active (pushed 2026-12-10) | Must disable anonymous access in production compose | Low | **Integrate (Optional Sidecar)** | Optional compose broker profile for IIoT MQTT workflows |
| 19 | [`thingsboard/thingsboard-gateway`](https://github.com/thingsboard/thingsboard-gateway) | Multi-protocol IIoT edge gateway | Python | Apache-2.0 | High (2,222 ★) | Active (`3.8.7`, 2026-12-01) | Tightly coupled to ThingsBoard Cloud API & telemetry schema | Medium | **Study / Pattern Reference** | Excellent connector pattern reference, but ForgeOT requires custom IEC 62443 read-only defaults, signed config & mTLS write-approval gates |

### Category D: Industrial Simulation & Virtual Factories

| # | Repository & URL | Purpose | Main Tech | License | Maturity & Stats | Maintenance | Security Considerations | Integration Difficulty | Decision | Reason |
|---|---|---|---|---|---|---|---|---|---|---|
| 20 | [`frangoteam/FUXA`](https://github.com/frangoteam/FUXA) | Web SCADA/HMI dashboard & device poller | Node.js / Angular | MIT | High (5,382 ★) | Active (`v1.3.6`, 2026-11-20) | Standalone Angular app with own SQLite/auth; harder to unify RBAC | High | **Study (UI Inspiration)** | Inspires industrial HMI gauges/P&ID layouts, while ForgeOT builds unified Next.js React SCADA + physics engine |
| 21 | [`thiagoralves/OpenPLC_v3`](https://github.com/thiagoralves/OpenPLC_v3) | IEC 61131-3 soft PLC runtime | C++ / Python | GPL-3.0 | Legacy (1,588 ★) | **Archived** (2026-04-04) | Strong copyleft GPL-3.0 + archived upstream | High | **Reject** | Archived and GPL-3.0; unsafe base for commercial platform |
| 22 | [`Autonomy-Logic/openplc-runtime`](https://github.com/Autonomy-Logic/openplc-runtime) | Successor OpenPLC v4 runtime | Python / C++ | GPL-3.0 | Emerging (492 ★) | Active (pushed 2026-12-10) | GPL-3.0 strong copyleft prevents embedding | Medium | **Reject Core Embed (External Target OK)** | Cannot embed GPL-3.0 in commercial core; ForgeOT can connect to external OpenPLC instances over Modbus TCP |
| 23 | [`mifsut-com/industrial-protocol-emulator`](https://github.com/mifsut-com/industrial-protocol-emulator) | Multi-protocol industrial emulator | Python | MIT | Early (4 ★) | Active (pushed 2026-12-07) | Early-stage project lacking physics simulation & fault scenarios | Low | **Replace (Build Unified Engine)** | ForgeOT needs coupled process physics (tank mass balance, thermal dynamics, pump curves) + PyModbus `SimDevice` |
| 24 | [`serhmarch/ModbusTools`](https://github.com/serhmarch/ModbusTools) | Desktop Modbus TCP/RTU client/server GUI | C++ / Qt | GPL-3.0 | Moderate (562 ★) | Active (pushed 2026-12-02) | Desktop Qt app + GPL-3.0 | High | **Reject** | Desktop-only & GPL-3.0; ForgeOT builds browser-native Workbench directly over FastAPI + PyModbus |

### Category E: Network Architecture & Simulation

| # | Repository & URL | Purpose | Main Tech | License | Maturity & Stats | Maintenance | Security Considerations | Integration Difficulty | Decision | Reason |
|---|---|---|---|---|---|---|---|---|---|---|
| 25 | [`xyflow/xyflow`](https://github.com/xyflow/xyflow) | Interactive node-edge diagram library (`@xyflow/react`) | TypeScript / React | MIT | Very High (39,362 ★) | Very Active (pushed 2026-12-10) | Pure client UI library; zero server attack surface | Low | **Reuse (Adopt Core)** | Powers Network Engineering Studio, Virtual Factory Canvas, and C4/UML Architecture Designer |
| 26 | [`srl-labs/containerlab`](https://github.com/srl-labs/containerlab) | Container-based network lab orchestrator | Go | BSD-3-Clause | High (3,006 ★) | Active (`v0.83.0`, 2026-11-07) | Requires host root/NET_ADMIN privileges for veth pair wiring | Medium | **Integrate (YAML Topology Export/Compat)** | ForgeOT generates valid Containerlab `.clab.yml` topologies alongside interactive IPv4/VLAN/firewall validation & real socket probes |
| 27 | [`GNS3/gns3-server`](https://github.com/GNS3/gns3-server) | Heavyweight QEMU/Dynamips network simulator | Python | GPL-3.0 | High (1,054 ★) | Active (pushed 2026-12-11) | GPL-3.0 + requires KVM/nested virtualization unavailable in many cloud/macOS hosts | High | **Reject** | Heavyweight KVM requirement & GPL-3.0; Containerlab YAML + real container/TCP probes work reliably everywhere |

### Category F: Software Architecture & Engineering Management

| # | Repository & URL | Purpose | Main Tech | License | Maturity & Stats | Maintenance | Security Considerations | Integration Difficulty | Decision | Reason |
|---|---|---|---|---|---|---|---|---|---|---|
| 28 | [`likec4/likec4`](https://github.com/likec4/likec4) | Architecture-as-code C4 DSL & viewer | TypeScript | MIT | High (~6k ★) | Active | Client/build-time DSL compiler | Medium | **Pattern Reuse (DSL + @xyflow/react)** | Inspired ForgeOT's text-to-diagram C4/UML model paired with native SQL-persisted decomposition & traceability |
| 29 | [`c4hero/c4hero`](https://github.com/c4hero/c4hero) | Local-first React Flow + Structurizr DSL editor | TypeScript | Apache-2.0 | Emerging (65 ★) | Active (pushed 2026-12-11) | Browser-only without enterprise RBAC or task generation | Low | **Pattern Reference** | Validates React Flow + C4 DSL bidirectional editing pattern |
| 30 | [`mermaid-js/mermaid`](https://github.com/mermaid-js/mermaid) | Text-to-diagram renderer (sequence, class, flowchart) | TypeScript | MIT | Very High (91,415 ★) | Very Active (`12.4.1`, 2026-12-01) | Render with `securityLevel: 'strict'` to prevent SVG XSS | Low | **Reuse (Adopt)** | Renders Sequence, Class, Deployment, and Documentation diagrams cleanly alongside interactive `@xyflow/react` |
| 31 | [`makeplane/plane`](https://github.com/makeplane/plane) | Open-source Jira/Linear project management | TS / Python / Django | AGPL-3.0 | Very High (64,127 ★) | Active (pushed 2026-12-11) | AGPL-3.0 copyleft; separate Django stack | High | **Reject** | AGPL-3.0 incompatible with commercial core; ForgeOT needs architecture-linked task generation & OT skills matrix |
| 32 | [`drawdb-io/drawdb`](https://github.com/drawdb-io/drawdb) | Browser DB schema / ERD editor | JavaScript / React | AGPL-3.0 | Very High (40,505 ★) | Active (pushed 2026-12-09) | AGPL-3.0 restricts SaaS/commercial reuse | Medium | **Reject** | Cannot embed AGPL-3.0 source; ForgeOT data contracts use JSON Schema + native canvas |
| 33 | [`fastapi/full-stack-fastapi-template`](https://github.com/fastapi/full-stack-fastapi-template) | FastAPI + React + PostgreSQL reference architecture | Python / TS | MIT | Very High (46,454 ★) | Active (pushed 2026-12-09) | Uses JWT + Pydantic v2 best practices | Low | **Reference Architecture** | Guides project layout, Alembic migration discipline, and Docker Compose healthchecks |

### Category G: Monitoring & Operational Management

| # | Repository & URL | Purpose | Main Tech | License | Maturity & Stats | Maintenance | Security Considerations | Integration Difficulty | Decision | Reason |
|---|---|---|---|---|---|---|---|---|---|---|
| 34 | [`prometheus/client_python`](https://github.com/prometheus/client_python) | Official Python Prometheus instrumentation | Python | Apache-2.0 | Very High (4,387 ★) | Active (`v0.26.0`, 2026-07-24) | Expose `/metrics` safely without leaking secrets/PII in labels | Low | **Reuse (Adopt)** | Exposes backend API, Modbus request rates, simulation tick duration, and Edge telemetry metrics |
| 35 | [`prometheus/prometheus`](https://github.com/prometheus/prometheus) | Time-series metrics scraper & alerting | Go | Apache-2.0 | Very High (68,520 ★) | Active (pushed 2026-12-11) | Isolate metrics network inside Docker Compose | Low | **Integrate (Infra Sidecar)** | Deployed in `infrastructure/monitoring/` to scrape ForgeOT backend |
| 36 | [`grafana/grafana`](https://github.com/grafana/grafana) | Observability dashboards | Go / TS | AGPL-3.0 | Very High (78,599 ★) | Active (pushed 2026-12-11) | AGPL-3.0 applies only if modifying/redistributing Grafana itself; external unmodified container is safe | Low | **Integrate (External Infra Sidecar Only)** | Provisioned as external ops dashboard sidecar (`3001`), never embedded in ForgeOT frontend/backend source |
| 37 | [`timescale/timescaledb`](https://github.com/timescale/timescaledb) | PostgreSQL time-series extension | C | Apache-2.0 / TSL | Very High (23,956 ★) | Active (pushed 2026-12-10) | Apache-2.0 core; TSL restricts managed DB SaaS hosting | Low | **Compatible Schema Strategy** | Telemetry schema uses PostgreSQL-native time partitioning/indexing with optional `create_hypertable` hook when TimescaleDB is loaded |
| 38 | [`open-telemetry/opentelemetry-python`](https://github.com/open-telemetry/opentelemetry-python) | Distributed tracing & telemetry SDK | Python | Apache-2.0 | High (2,741 ★) | Active (pushed 2026-12-11) | Scrub auth headers & secrets from trace spans | Low | **Reuse (Adopt)** | Instruments FastAPI requests and cross-module traces cleanly |

---

## Isolated Probe Validation Results (`/tmp/forgeot_probe`)

Before architectural lock-in, we installed and verified candidate Python dependencies in an isolated Python 3.13.12 virtualenv (`/tmp/forgeot_probe`):
1. **`pymodbus==3.16.3` API Verification**:
   - Confirmed `ModbusDeviceContext` / `ModbusSequentialDataBlock` are deprecated in `v3.16.3` and raise `TypeError` when instantiated with address `0` (`SimData(address - 1)` check).
   - Verified `pymodbus.simulator.SimDevice` + `SimData` + `DataType` + `SimAction` works cleanly with zero deprecation warnings.
   - Verified `ModbusTcpServer(sim_device, address=...).serve_forever(background=True)` and `AsyncModbusTcpClient` read/write round-trips.
   - Verified `ModbusSerialServer` + `AsyncModbusSerialClient` over paired OS PTYs (`pty.openpty()`) with genuine RTU framing and Modbus CRC-16 bytes (`01 03 00 00 00 03 05 cb` -> `01 03 06 00 64 00 c8 01 2c d1 0e`).
   - Verified `trace_packet` callback captures exact TX/RX wire hex bytes for Workbench diagnostics.
2. **`fastapi==0.167.0`, `sqlalchemy==2.1.10`, `asyncpg==0.32.0`, `asyncua==2.2.0`, `paho-mqtt==2.2.0`, `dulwich==1.2.22`**: All resolved and imported cleanly on Python 3.13.12 arm64.

---

## Integration Risks & Mitigations
- **Risk 1 (Docker Socket Exposure)**: Mounting `/var/run/docker.sock` inside user containers grants host root. **Mitigation**: Only the control-plane execution orchestrator talks to Docker; user containers run non-root with `--cap-drop=ALL`, `--security-opt=no-new-privileges`, memory/CPU/PID quotas, and isolated project bridge networks.
- **Risk 2 (License Contamination)**: GPL-3.0 / AGPL-3.0 libraries (`OpenPLC`, `Plane`, `DrawDB`, `GNS3`) restrict commercial SaaS/proprietary distribution. **Mitigation**: Excluded from core codebase; external monitoring uses unmodified sidecar containers only.
- **Risk 3 (PyModbus 3.x Breaking Changes)**: Tutorials referencing `unit=` or `slave=` fail on `pymodbus>=3.10`. **Mitigation**: Standardized all internal clients, templates, and AI code generators on `device_id=` and `SimDevice`/`SimData`.
