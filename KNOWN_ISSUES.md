# KNOWN_ISSUES.md — Active Defects, Risks & Mitigations

| ID | Area | Severity | Description | Status / Mitigation |
|---|---|---|---|---|
| KI-001 | Hardware Rig | Info (Environment) | No physical PLC or USB-to-RS-485 hardware adapter is attached to the build machine. | Full protocol simulation (`pymodbus 3.16.3` TCP + `pty` RTU), `edge-agent/`, and HIL test plan delivered in `docs/HARDWARE_VALIDATION.md`; physical rig sign-off remains outstanding. |
| KI-002 | Host Proxy | Info (Local Shell) | Host environment injects `HTTP_PROXY=127.0.0.1:52032` without `NO_PROXY`, causing `curl`/`httpx` against `127.0.0.1` to return `400 Direct IP access is not allowed` unless proxy vars are bypassed. | Documented; `scripts/verify.sh` and `scripts/deploy.sh` unset proxy env or use `--noproxy '*'` for loopback checks. |
| KI-003 | PyModbus Error Length | Resolved | Verbose PyModbus error strings exceeded `VARCHAR(64)` on `modbus_frame_logs.error_code` under PostgreSQL 17. | Fixed via Alembic `0002_widen_modbus_error_code` (`Text`) and verified on PostgreSQL 17. |
| KI-004 | Port Allocation | Resolved | Host/Compose port conflicts on fixed `15100+` range when running concurrent backend processes. | Updated `ModbusRuntimeManager.allocate_port()` to probe OS TCP socket availability before assigning ports. |
