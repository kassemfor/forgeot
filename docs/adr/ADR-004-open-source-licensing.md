# ADR-004: Permissive Open-Source Reuse Policy

- **Status:** Accepted
- **Date:** 2026-12-11
- **Context:** ForgeOT must be commercially viable for enterprise deployment while reusing mature open-source tools.
- **Decision:** Embed only permissive MIT, BSD-3-Clause, Apache-2.0, and EDL-1.0 libraries in core code (`monaco-editor`, `@xyflow/react`, `xterm.js`, `mermaid`, `pymodbus`, `pyserial`, `dulwich` under Apache-2.0, `fastapi`, `prometheus/client_python`). Keep optional `opcua-asyncio` (LGPL-3.0) isolated behind the pluggable `DeviceAdapter` interface. Keep `grafana` (AGPL-3.0) strictly as an external sidecar container. Exclude GPL/AGPL tools (`OpenPLC`, `Plane`, `DrawDB`, `GNS3`, `ModbusTools`) from ForgeOT source code.
- **Consequences:** Clean commercial licensing posture with zero copyleft contamination.
