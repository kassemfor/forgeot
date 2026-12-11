"""Module 5: Genuine Modbus TCP & RTU/RS-485 Engine (PyModbus 3.16 SimDevice + PTY Virtual Serial + Register Encoding + Hex Diagnostics)."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import pty
import struct
import time
from dataclasses import dataclass, field
from typing import Any

import pymodbus.client as mc
import pymodbus.server as ms
from pymodbus.constants import ExcCodes
from pymodbus.simulator import DataType, SimData, SimDevice

from ...core.config import get_settings
from ...core.metrics import MODBUS_ERRORS_TOTAL, MODBUS_OPERATIONS_TOTAL


def compute_modbus_crc16(frame_without_crc: bytes) -> bytes:
    """Calculate standard Modbus RTU CRC-16 (little-endian 2 bytes, polynomial 0xA001)."""
    crc = 0xFFFF
    for byte in frame_without_crc:
        crc ^= byte
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc.to_bytes(2, "little")


def verify_modbus_rtu_crc(frame: bytes) -> bool:
    if len(frame) < 4:
        return False
    return compute_modbus_crc16(frame[:-2]) == frame[-2:]


def protocol_to_reference_address(register_type: str, protocol_address: int) -> str:
    """Convert 0-based protocol address to 1-based Modbus documentation reference (e.g. HR 0 -> 40001)."""
    base_map = {
        "coil": 1,
        "discrete_input": 10001,
        "input_register": 30001,
        "holding_register": 40001,
    }
    base = base_map.get(register_type, 40001)
    return str(base + protocol_address)


def reference_to_protocol_address(reference_address: int) -> tuple[str, int]:
    """Convert 1-based documentation address (e.g. 40005) into (register_type, 0-based protocol_address)."""
    if 1 <= reference_address <= 9999:
        return "coil", reference_address - 1
    if 10001 <= reference_address <= 19999:
        return "discrete_input", reference_address - 10001
    if 30001 <= reference_address <= 39999:
        return "input_register", reference_address - 30001
    if 40001 <= reference_address <= 49999:
        return "holding_register", reference_address - 40001
    return "holding_register", max(0, reference_address)


def encode_register_value(
    value: float | int,
    data_type: str = "uint16",
    byte_order: str = "ABCD",
    scale: float = 1.0,
    offset: float = 0.0,
) -> list[int]:
    """Encode engineering value into 1 or 2 16-bit Modbus registers respecting byte/word ordering."""
    raw_val = (float(value) - offset) / (scale if scale != 0 else 1.0)
    dt = data_type.lower()
    if dt == "uint16":
        return [int(max(0, min(65535, round(raw_val))))]
    if dt == "int16":
        packed = struct.pack(">h", int(max(-32768, min(32767, round(raw_val)))))
        return [struct.unpack(">H", packed)[0]]

    if dt == "int32":
        raw_bytes = struct.pack(">i", int(round(raw_val)))
    elif dt == "uint32":
        raw_bytes = struct.pack(">I", int(max(0, round(raw_val))))
    elif dt == "float32":
        raw_bytes = struct.pack(">f", float(raw_val))
    else:
        return [int(round(raw_val)) & 0xFFFF]

    a, b, c, d = raw_bytes[0:1], raw_bytes[1:2], raw_bytes[2:3], raw_bytes[3:4]
    order_map = {
        "ABCD": a + b + c + d,
        "CDAB": c + d + a + b,
        "DCBA": d + c + b + a,
        "BADC": b + a + d + c,
    }
    ordered = order_map.get(byte_order.upper(), raw_bytes)
    r0, r1 = struct.unpack(">HH", ordered)
    return [r0, r1]


def decode_register_values(
    registers: list[int],
    data_type: str = "uint16",
    byte_order: str = "ABCD",
    scale: float = 1.0,
    offset: float = 0.0,
) -> float | int:
    """Decode 1 or 2 16-bit Modbus registers back into scaled engineering units."""
    if not registers:
        return 0
    dt = data_type.lower()
    if dt == "uint16":
        return round(registers[0] * scale + offset, 4) if scale != 1.0 or offset != 0.0 else registers[0]
    if dt == "int16":
        raw_int = struct.unpack(">h", struct.pack(">H", registers[0] & 0xFFFF))[0]
        return round(raw_int * scale + offset, 4) if scale != 1.0 or offset != 0.0 else raw_int

    if len(registers) < 2:
        return registers[0]

    ordered_bytes = struct.pack(">HH", registers[0] & 0xFFFF, registers[1] & 0xFFFF)
    b0, b1, b2, b3 = ordered_bytes[0:1], ordered_bytes[1:2], ordered_bytes[2:3], ordered_bytes[3:4]
    rev_map = {
        "ABCD": b0 + b1 + b2 + b3,
        "CDAB": b2 + b3 + b0 + b1,
        "DCBA": b3 + b2 + b1 + b0,
        "BADC": b1 + b0 + b3 + b2,
    }
    big_bytes = rev_map.get(byte_order.upper(), ordered_bytes)
    if dt == "int32":
        raw = struct.unpack(">i", big_bytes)[0]
    elif dt == "uint32":
        raw = struct.unpack(">I", big_bytes)[0]
    elif dt == "float32":
        raw = struct.unpack(">f", big_bytes)[0]
    else:
        raw = registers[0]
    return round(raw * scale + offset, 4)


def parse_register_map_csv(csv_text: str) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(csv_text))
    items: list[dict[str, Any]] = []
    for row in reader:
        reg_type = (row.get("register_type") or "holding_register").strip()
        proto_addr = int(row.get("protocol_address") or 0)
        items.append(
            {
                "name": (row.get("name") or f"reg_{proto_addr}").strip(),
                "register_type": reg_type,
                "protocol_address": proto_addr,
                "reference_address": protocol_to_reference_address(reg_type, proto_addr),
                "data_type": (row.get("data_type") or "uint16").strip(),
                "byte_order": (row.get("byte_order") or "ABCD").strip(),
                "scale": float(row.get("scale") or 1.0),
                "offset": float(row.get("offset") or 0.0),
                "unit": (row.get("unit") or "").strip(),
                "writable": str(row.get("writable") or "false").lower() in {"true", "1", "yes"},
            }
        )
    return items


def export_register_map_csv(register_map: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    fields = [
        "name",
        "register_type",
        "protocol_address",
        "reference_address",
        "data_type",
        "byte_order",
        "scale",
        "offset",
        "unit",
        "writable",
    ]
    writer = csv.DictWriter(buf, fieldnames=fields)
    writer.writeheader()
    for item in register_map:
        row = {k: item.get(k, "") for k in fields}
        if not row["reference_address"]:
            row["reference_address"] = protocol_to_reference_address(
                str(item.get("register_type", "holding_register")),
                int(item.get("protocol_address", 0)),
            )
        writer.writerow(row)
    return buf.getvalue()


@dataclass
class VirtualSerialPair:
    """Bidirectional OS PTY pair simulating an RS-485 serial bus without socat."""

    server_port: str
    client_port: str
    master_server_fd: int
    slave_server_fd: int
    master_client_fd: int
    slave_client_fd: int
    inject_crc_fault: bool = False
    _loop: asyncio.AbstractEventLoop | None = None

    def start_bridge(self) -> None:
        loop = asyncio.get_running_loop()
        self._loop = loop
        os.set_blocking(self.master_server_fd, False)
        os.set_blocking(self.master_client_fd, False)

        def fwd(src: int, dst: int, is_server_tx: bool) -> None:
            try:
                data = os.read(src, 4096)
                if not data:
                    return
                if is_server_tx and self.inject_crc_fault and len(data) >= 4:
                    # Flip final CRC byte to trigger authentic CRC validation failure on RTU client
                    corrupted = bytearray(data)
                    corrupted[-1] ^= 0xFF
                    data = bytes(corrupted)
                os.write(dst, data)
            except (BlockingIOError, OSError):
                pass

        loop.add_reader(self.master_server_fd, fwd, self.master_server_fd, self.master_client_fd, True)
        loop.add_reader(self.master_client_fd, fwd, self.master_client_fd, self.master_server_fd, False)

    def close(self) -> None:
        if self._loop:
            try:
                self._loop.remove_reader(self.master_server_fd)
            except Exception:
                pass
            try:
                self._loop.remove_reader(self.master_client_fd)
            except Exception:
                pass
        for fd in (self.master_server_fd, self.slave_server_fd, self.master_client_fd, self.slave_client_fd):
            try:
                os.close(fd)
            except OSError:
                pass


def create_virtual_serial_pair() -> VirtualSerialPair:
    m1, s1 = pty.openpty()
    m2, s2 = pty.openpty()
    pair = VirtualSerialPair(
        server_port=os.ttyname(s1),
        client_port=os.ttyname(s2),
        master_server_fd=m1,
        slave_server_fd=s1,
        master_client_fd=m2,
        slave_client_fd=s2,
    )
    pair.start_bridge()
    return pair


@dataclass
class ManagedModbusDeviceServer:
    device_id: str
    protocol: str  # modbus_tcp | modbus_rtu
    host: str
    port: int
    unit_id: int
    server: ms.ModbusTcpServer | ms.ModbusSerialServer
    serial_pair: VirtualSerialPair | None = None
    fault_mode: str | None = None  # None | timeout | invalid_register | crc_error | disconnected
    latency_inject_ms: int = 0
    recent_frames: list[dict[str, Any]] = field(default_factory=list)
    coils: list[bool] = field(default_factory=lambda: [False] * 64)
    discrete_inputs: list[bool] = field(default_factory=lambda: [False] * 64)
    holding_registers: list[int] = field(default_factory=lambda: [0] * 128)
    input_registers: list[int] = field(default_factory=lambda: [0] * 128)


class ModbusRuntimeManager:
    """Registry managing real PyModbus 3.16 TCP and RTU virtual servers per device."""

    def __init__(self) -> None:
        self._servers: dict[str, ManagedModbusDeviceServer] = {}
        self._next_port = get_settings().modbus_port_start

    def allocate_port(self) -> int:
        import socket

        used = {s.port for s in self._servers.values() if s.protocol == "modbus_tcp"}
        settings = get_settings()
        for offset in range(settings.modbus_port_end - settings.modbus_port_start + 1):
            p = settings.modbus_port_start + ((self._next_port - settings.modbus_port_start + offset) % (settings.modbus_port_end - settings.modbus_port_start + 1))
            if p in used:
                continue
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(("0.0.0.0", p))
                self._next_port = p + 1 if p < settings.modbus_port_end else settings.modbus_port_start
                return p
            except OSError:
                continue
            finally:
                sock.close()
        return settings.modbus_port_start

    def get(self, device_id: str) -> ManagedModbusDeviceServer | None:
        return self._servers.get(device_id)

    def list_active(self) -> list[dict[str, Any]]:
        return [
            {
                "device_id": s.device_id,
                "protocol": s.protocol,
                "host": s.host,
                "port": s.port,
                "unit_id": s.unit_id,
                "serial_client_port": s.serial_pair.client_port if s.serial_pair else None,
                "fault_mode": s.fault_mode,
            }
            for s in self._servers.values()
        ]

    async def start_server(
        self,
        *,
        device_id: str,
        protocol: str = "modbus_tcp",
        host: str = "127.0.0.1",
        port: int | None = None,
        unit_id: int = 1,
        baud_rate: int = 9600,
        parity: str = "N",
        stop_bits: int = 1,
        initial_hr: list[int] | None = None,
        initial_ir: list[int] | None = None,
        initial_co: list[bool] | None = None,
        initial_di: list[bool] | None = None,
    ) -> ManagedModbusDeviceServer:
        if device_id in self._servers:
            await self.stop_server(device_id)

        co_init = list(initial_co or ([False] * 64))
        di_init = list(initial_di or ([False] * 64))
        hr_init = list(initial_hr or ([0] * 128))
        ir_init = list(initial_ir or ([0] * 128))

        managed_ref: dict[str, ManagedModbusDeviceServer] = {}

        async def sim_action(
            function_code: int,
            start_address: int,
            address: int,
            count: int,
            current_registers: list[int],
            set_values: list[int] | list[bool] | None,
        ) -> ExcCodes | None:
            m = managed_ref.get("srv")
            if m is None:
                return None
            if m.fault_mode == "timeout" or m.latency_inject_ms > 0:
                delay = 3.5 if m.fault_mode == "timeout" else (m.latency_inject_ms / 1000.0)
                await asyncio.sleep(delay)
            if m.fault_mode == "invalid_register":
                return ExcCodes.ILLEGAL_ADDRESS
            if m.fault_mode == "slave_failure":
                return ExcCodes.SLAVE_FAILURE
            # Sync external Modbus client writes into local shadow buffers for factory physics
            if set_values is not None:
                if function_code in (5, 15):
                    for idx, val in enumerate(set_values):
                        if address + idx < len(m.coils):
                            m.coils[address + idx] = bool(val)
                elif function_code in (6, 16):
                    for idx, val in enumerate(set_values):
                        if address + idx < len(m.holding_registers):
                            m.holding_registers[address + idx] = int(val)
            return None

        sim_dev = SimDevice(
            id=unit_id,
            simdata=(
                [SimData(0, values=co_init, datatype=DataType.BITS)],
                [SimData(0, values=di_init, datatype=DataType.BITS)],
                [SimData(0, values=hr_init, datatype=DataType.UINT16)],
                [SimData(0, values=ir_init, datatype=DataType.UINT16)],
            ),
            action=sim_action,
        )

        def trace_pkt(sending: bool, data: bytes) -> bytes:
            m = managed_ref.get("srv")
            if m is not None:
                m.recent_frames.append(
                    {
                        "direction": "RX_REPLY_TX" if sending else "TX_REQ_RX",
                        "hex": data.hex(" "),
                        "timestamp": time.time(),
                    }
                )
                if len(m.recent_frames) > 200:
                    m.recent_frames = m.recent_frames[-200:]
            return data

        serial_pair: VirtualSerialPair | None = None
        actual_port = port or self.allocate_port()
        bind_host = host or get_settings().modbus_bind_host

        if protocol == "modbus_rtu":
            serial_pair = create_virtual_serial_pair()
            srv = ms.ModbusSerialServer(
                sim_dev,
                port=serial_pair.server_port,
                baudrate=baud_rate,
                bytesize=8,
                parity=parity,
                stopbits=stop_bits,
                trace_packet=trace_pkt,
            )
            await srv.serve_forever(background=True)
        else:
            # Bind on 0.0.0.0 when running inside Docker so sandbox containers can reach via host.docker.internal
            listen_addr = "0.0.0.0" if bind_host == "127.0.0.1" else bind_host
            srv = ms.ModbusTcpServer(
                sim_dev,
                address=(listen_addr, actual_port),
                trace_packet=trace_pkt,
            )
            await srv.serve_forever(background=True)

        managed = ManagedModbusDeviceServer(
            device_id=device_id,
            protocol=protocol,
            host=bind_host,
            port=actual_port,
            unit_id=unit_id,
            server=srv,
            serial_pair=serial_pair,
            coils=co_init,
            discrete_inputs=di_init,
            holding_registers=hr_init,
            input_registers=ir_init,
        )
        managed_ref["srv"] = managed
        self._servers[device_id] = managed
        return managed

    async def stop_server(self, device_id: str) -> None:
        m = self._servers.pop(device_id, None)
        if m is None:
            return
        try:
            await m.server.shutdown()
        except Exception:
            pass
        if m.serial_pair:
            m.serial_pair.close()

    async def stop_all(self) -> None:
        for did in list(self._servers.keys()):
            await self.stop_server(did)

    async def sync_registers(
        self,
        device_id: str,
        *,
        coils: dict[int, bool] | None = None,
        discrete_inputs: dict[int, bool] | None = None,
        holding_registers: dict[int, int] | None = None,
        input_registers: dict[int, int] | None = None,
    ) -> None:
        m = self._servers.get(device_id)
        if m is None:
            return
        if coils:
            for addr, val in coils.items():
                if 0 <= addr < len(m.coils):
                    m.coils[addr] = bool(val)
            await m.server.async_setValues(m.unit_id, 1, 0, m.coils)
        if discrete_inputs:
            for addr, val in discrete_inputs.items():
                if 0 <= addr < len(m.discrete_inputs):
                    m.discrete_inputs[addr] = bool(val)
            await m.server.async_setValues(m.unit_id, 2, 0, m.discrete_inputs)
        if holding_registers:
            for addr, val in holding_registers.items():
                if 0 <= addr < len(m.holding_registers):
                    m.holding_registers[addr] = int(val) & 0xFFFF
            await m.server.async_setValues(m.unit_id, 3, 0, m.holding_registers)
        if input_registers:
            for addr, val in input_registers.items():
                if 0 <= addr < len(m.input_registers):
                    m.input_registers[addr] = int(val) & 0xFFFF
            await m.server.async_setValues(m.unit_id, 4, 0, m.input_registers)

    def set_fault(self, device_id: str, fault_mode: str | None) -> None:
        m = self._servers.get(device_id)
        if m is None:
            return
        m.fault_mode = fault_mode
        if m.serial_pair:
            m.serial_pair.inject_crc_fault = fault_mode == "crc_error"

    async def execute_client_operation(
        self,
        *,
        protocol: str,  # tcp | rtu
        host: str = "127.0.0.1",
        port: int = 15100,
        serial_port: str | None = None,
        baud_rate: int = 9600,
        parity: str = "N",
        stop_bits: int = 1,
        unit_id: int = 1,
        register_type: str = "holding_register",
        operation: str = "read",  # read | write
        address: int = 0,
        count: int = 1,
        values: list[int | bool] | None = None,
        timeout_sec: float = 2.0,
        retries: int = 1,
        data_type: str = "uint16",
        byte_order: str = "ABCD",
        scale: float = 1.0,
        offset: float = 0.0,
    ) -> dict[str, Any]:
        """Run a genuine PyModbus TCP or RTU client operation and return decoded data + raw TX/RX hex frames."""
        captured: list[dict[str, str]] = []
        crc_ok = True

        def client_trace(sending: bool, data: bytes) -> bytes:
            nonlocal crc_ok
            direction = "TX" if sending else "RX"
            if protocol == "rtu" and not sending:
                if not verify_modbus_rtu_crc(data):
                    crc_ok = False
            captured.append({"direction": direction, "hex": data.hex(" ")})
            return data

        t0 = time.perf_counter()
        if protocol == "rtu":
            if not serial_port:
                return {
                    "success": False,
                    "error": "No serial port configured for RTU operation",
                    "frames": [],
                    "crc_valid": False,
                    "latency_ms": 0.0,
                }
            client: Any = mc.AsyncModbusSerialClient(
                port=serial_port,
                baudrate=baud_rate,
                bytesize=8,
                parity=parity,
                stopbits=stop_bits,
                timeout=timeout_sec,
                retries=retries,
                trace_packet=client_trace,
            )
        else:
            client = mc.AsyncModbusTcpClient(
                host=host,
                port=port,
                timeout=timeout_sec,
                retries=retries,
                trace_packet=client_trace,
            )

        try:
            connected = await client.connect()
            if not connected:
                MODBUS_OPERATIONS_TOTAL.labels(protocol=protocol, operation=operation, status="connect_failed").inc()
                MODBUS_ERRORS_TOTAL.labels(protocol=protocol, error_type="connection_failed").inc()
                return {
                    "success": False,
                    "error": f"Connection failed to {serial_port if protocol == 'rtu' else f'{host}:{port}'}",
                    "frames": captured,
                    "crc_valid": crc_ok,
                    "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
                }

            if operation == "read":
                if register_type == "coil":
                    resp = await client.read_coils(address, count=count, device_id=unit_id)
                    raw_vals = list(resp.bits[:count]) if not resp.isError() else []
                elif register_type == "discrete_input":
                    resp = await client.read_discrete_inputs(address, count=count, device_id=unit_id)
                    raw_vals = list(resp.bits[:count]) if not resp.isError() else []
                elif register_type == "input_register":
                    resp = await client.read_input_registers(address, count=count, device_id=unit_id)
                    raw_vals = list(resp.registers) if not resp.isError() else []
                else:
                    resp = await client.read_holding_registers(address, count=count, device_id=unit_id)
                    raw_vals = list(resp.registers) if not resp.isError() else []
            else:
                vals = values or [0]
                if register_type == "coil":
                    bvals = [bool(v) for v in vals]
                    resp = (
                        await client.write_coil(address, bvals[0], device_id=unit_id)
                        if len(bvals) == 1
                        else await client.write_coils(address, bvals, device_id=unit_id)
                    )
                    raw_vals = bvals
                else:
                    ivals = [int(v) & 0xFFFF for v in vals]
                    resp = (
                        await client.write_register(address, ivals[0], device_id=unit_id)
                        if len(ivals) == 1
                        else await client.write_registers(address, ivals, device_id=unit_id)
                    )
                    raw_vals = ivals

            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            if resp.isError():
                err_str = str(resp)
                err_type = "crc_failure" if not crc_ok else "modbus_exception"
                MODBUS_OPERATIONS_TOTAL.labels(protocol=protocol, operation=operation, status="error").inc()
                MODBUS_ERRORS_TOTAL.labels(protocol=protocol, error_type=err_type).inc()
                return {
                    "success": False,
                    "error": err_str,
                    "raw_values": [],
                    "decoded_value": None,
                    "reference_address": protocol_to_reference_address(register_type, address),
                    "frames": captured,
                    "crc_valid": crc_ok,
                    "latency_ms": latency_ms,
                }

            decoded: Any = raw_vals
            if operation == "read" and register_type in {"holding_register", "input_register"} and raw_vals:
                decoded = decode_register_values(raw_vals, data_type, byte_order, scale, offset)

            MODBUS_OPERATIONS_TOTAL.labels(protocol=protocol, operation=operation, status="ok").inc()
            return {
                "success": True,
                "error": None,
                "raw_values": raw_vals,
                "decoded_value": decoded,
                "protocol_address": address,
                "reference_address": protocol_to_reference_address(register_type, address),
                "frames": captured,
                "crc_valid": crc_ok,
                "latency_ms": latency_ms,
            }
        except Exception as exc:
            MODBUS_OPERATIONS_TOTAL.labels(protocol=protocol, operation=operation, status="exception").inc()
            MODBUS_ERRORS_TOTAL.labels(protocol=protocol, error_type="timeout_or_io").inc()
            return {
                "success": False,
                "error": str(exc),
                "raw_values": [],
                "decoded_value": None,
                "frames": captured,
                "crc_valid": crc_ok,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            }
        finally:
            client.close()


modbus_runtime = ModbusRuntimeManager()
