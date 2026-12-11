# ADR-002: PyModbus 3.16 SimDevice + PTY Virtual Serial for Protocol Engine

- **Status:** Accepted
- **Date:** 2026-12-11
- **Context:** We need genuine Modbus TCP and Modbus RTU/RS-485 protocol execution, CRC validation, raw hex packet inspection, and fault injection without physical hardware.
- **Decision:** Adopt `pymodbus>=3.16` (BSD-3-Clause) using the modern `SimDevice`, `SimData`, and `SimAction` APIs (verified in `/tmp/forgeot_probe`), combined with OS pseudo-terminal pairs (`pty.openpty()`) bridged via asyncio for virtual RS-485 serial buses.
- **Alternatives Considered:** Legacy `ModbusSequentialDataBlock` (deprecated in pymodbus 3.16 and breaks on address 0); `pyModbusTCP` (lacks RTU); `socat` subprocesses (external binary dependency missing on clean hosts).
- **Consequences:** Zero deprecation warnings, exact wire-level TX/RX hex frame capture via `trace_packet`, native CRC-16 verification on RTU frames, and zero external serial emulator dependencies on macOS or Linux.
