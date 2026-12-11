# Hardware-in-the-Loop (HIL) Validation Report (`docs/HARDWARE_VALIDATION.md`)

## Physical Hardware Verification Status
**Status: OUTSTANDING — No physical PLC, RTU, or USB-to-RS-485 adapter is attached to the current build environment.**

Per ForgeOT engineering standards, we explicitly do **not** claim physical hardware compatibility has been verified on live industrial equipment. All protocol operations in this environment were verified against genuine PyModbus 3.16.3 TCP/RTU servers and OS PTY virtual serial ports.

## What Is Verified in Simulation & Software
- Genuine Modbus TCP (`AsyncModbusTcpClient` ↔ `ModbusTcpServer` `SimDevice`) read/write operations, raw MBAP hex frame tracing, timeout/exception injection.
- Genuine Modbus RTU (`AsyncModbusSerialClient` ↔ `ModbusSerialServer`) over bidirectional OS PTY virtual serial pairs with real CRC-16 calculation and wire CRC corruption fault verification.
- Standalone `edge-agent/` enrollment (X.509 mTLS CA), HMAC-signed configuration verification, SQLite offline telemetry buffer flush, and fail-closed read-only physical write guards.

## Physical Hardware-in-the-Loop (HIL) Test Plan (For Customer Rig)
| Test ID | Objective | Preconditions | Execution Procedure | Expected Result | Status |
|---|---|---|---|---|---|
| HIL-01 | Physical Edge Agent Enrollment | Linux IPC on OT DMZ, network route to ForgeOT HTTPS | Deploy `edge-agent/`, export enrollment token, start `forgeot-edge.service` | Agent receives X.509 cert & online heartbeat within 5s | Pending Rig |
| HIL-02 | RS-485 Serial Port Discovery | USB-RS485 converter (`/dev/ttyUSB0`) attached to physical RTU | Dispatch `rs485_diag` command via Edge Control Plane | Returns hardware port descriptor and baud/parity diagnostics | Pending Rig |
| HIL-03 | Physical Modbus Read-Only Polling | Physical PLC on `10.20.x.x:502` or `/dev/ttyUSB0`, `read_only_mode=True` | Register physical device (`source_mode=physical_edge`), read holding registers | Live physical telemetry recorded with `is_simulated=False`; any write attempt returns `403` | Pending Rig |
| HIL-04 | Guarded Physical Write with Human Approval | Physical test PLC with safe dummy coil/register in `write_allowlist` | Enable `allow_physical_write`, submit write within limits, second operator approves | Command queued, verified against HMAC signature, written once, logged in `audit_logs` | Pending Rig |
| HIL-05 | WAN Disconnect Buffering & Reconnect | Active Edge Agent polling physical PLC | Disconnect WAN uplink for 60s, reconnect | SQLite buffer queues 60 samples locally and flushes chronologically upon reconnect | Pending Rig |
| HIL-06 | Emergency Agent Revocation | Enrolled online Edge Agent | Click **Emergency Revoke** in Edge Gateway Management | Subsequent polls rejected (`403`), physical devices locked read-only immediately | Pending Rig |
