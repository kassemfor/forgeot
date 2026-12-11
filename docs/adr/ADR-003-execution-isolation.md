# ADR-003: Hardened Execution Service Without Host Docker Socket in Workspaces

- **Status:** Accepted
- **Date:** 2026-12-11
- **Context:** ForgeOT must execute user Python code and genuine Ubuntu Linux shell commands while preventing container escape and host compromise.
- **Decision:** Isolate execution orchestration exclusively inside the backend control plane (`services/python_studio`, `services/linux_lab`). User containers (`forgeot-python-sandbox`, `forgeot-linux-lab`) run non-root with capability drops, `no-new-privileges`, CPU/memory/PID/timeout quotas, and never receive `/var/run/docker.sock`.
- **Alternatives Considered:** Mounting host Docker socket into workspace containers (critical security vulnerability); Piston (lacks persistent project workspaces and simulation bridge); mocking shell output (violates genuine Linux lab requirement).
- **Consequences:** Secure multi-tenant execution with genuine Ubuntu 24.04 PTY terminals and real Python package/Modbus connectivity to the Virtual Factory.
