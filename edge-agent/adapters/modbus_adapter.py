"""Edge Hardware Adapters for Modbus TCP, Modbus RTU, RS-485 serial diagnostics, and local discovery."""

from __future__ import annotations

import asyncio
import socket
from typing import Any

import pymodbus.client as mc
import serial.tools.list_ports


def list_serial_interfaces() -> list[dict[str, str]]:
    """Inspect local RS-485 / RS-232 serial interfaces using PySerial."""
    ports = []
    for p in serial.tools.list_ports.comports():
        ports.append({"device": p.device, "description": p.description, "hwid": p.hwid})
    return ports


async def probe_modbus_tcp_endpoints(subnet_hosts: list[str], port: int = 502, timeout: float = 0.5) -> list[dict[str, Any]]:
    """Explicitly authorized network discovery of Modbus TCP endpoints on allowlisted hosts."""
    discovered: list[dict[str, Any]] = []
    for host in subnet_hosts:
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout)
            writer.close()
            await writer.wait_closed()
            discovered.append({"host": host, "port": port, "reachable": True})
        except Exception:
            continue
    return discovered


async def execute_modbus_read(
    *,
    protocol: str,
    host: str = "127.0.0.1",
    port: int = 502,
    serial_port: str | None = None,
    baud_rate: int = 9600,
    unit_id: int = 1,
    register_type: str = "holding_register",
    address: int = 0,
    count: int = 4,
) -> dict[str, Any]:
    client: Any
    if protocol == "modbus_rtu" and serial_port:
        client = mc.AsyncModbusSerialClient(port=serial_port, baudrate=baud_rate, timeout=2.0)
    else:
        client = mc.AsyncModbusTcpClient(host=host, port=port, timeout=2.0)

    await client.connect()
    try:
        if register_type == "coil":
            resp = await client.read_coils(address, count=count, device_id=unit_id)
            vals = list(resp.bits[:count]) if not resp.isError() else []
        elif register_type == "input_register":
            resp = await client.read_input_registers(address, count=count, device_id=unit_id)
            vals = list(resp.registers) if not resp.isError() else []
        else:
            resp = await client.read_holding_registers(address, count=count, device_id=unit_id)
            vals = list(resp.registers) if not resp.isError() else []
        return {"ok": not resp.isError(), "values": vals, "error": str(resp) if resp.isError() else None}
    finally:
        client.close()


async def execute_modbus_write_guarded(
    *,
    read_only_mode: bool,
    allowlist: list[int],
    protocol: str,
    host: str,
    port: int,
    serial_port: str | None,
    baud_rate: int,
    unit_id: int,
    register_type: str,
    address: int,
    value: int | bool,
) -> dict[str, Any]:
    """Fail-closed physical write guard enforced locally on the Edge Agent."""
    if read_only_mode:
        return {"ok": False, "error": "BLOCKED_BY_EDGE_READ_ONLY_MODE"}
    if allowlist and address not in allowlist:
        return {"ok": False, "error": f"BLOCKED_ADDRESS_NOT_ALLOWLISTED:{address}"}

    client: Any
    if protocol == "modbus_rtu" and serial_port:
        client = mc.AsyncModbusSerialClient(port=serial_port, baudrate=baud_rate, timeout=2.0)
    else:
        client = mc.AsyncModbusTcpClient(host=host, port=port, timeout=2.0)

    await client.connect()
    try:
        if register_type == "coil":
            resp = await client.write_coil(address, bool(value), device_id=unit_id)
        else:
            resp = await client.write_register(address, int(value) & 0xFFFF, device_id=unit_id)
        return {"ok": not resp.isError(), "error": str(resp) if resp.isError() else None}
    finally:
        client.close()
