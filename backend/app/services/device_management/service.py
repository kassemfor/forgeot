"""Pluggable Hardware & Simulation Device Adapter Framework (Section 7.3 & 7.5)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ...core.security import sign_edge_payload
from ...db.models import Device, EdgeCommand
from ..protocol_engine.service import modbus_runtime


class DeviceAdapter(ABC):
    """Standardized adapter interface shared identically by Simulation & Physical Hardware."""

    @abstractmethod
    async def connect(self, device: Device) -> dict[str, Any]: ...

    @abstractmethod
    async def disconnect(self, device: Device) -> dict[str, Any]: ...

    @abstractmethod
    async def read(self, device: Device, register_type: str, address: int, count: int) -> dict[str, Any]: ...

    @abstractmethod
    async def write(self, device: Device, register_type: str, address: int, value: int | bool) -> dict[str, Any]: ...

    @abstractmethod
    async def discover(self, device: Device) -> dict[str, Any]: ...

    @abstractmethod
    async def monitor(self, device: Device) -> dict[str, Any]: ...

    @abstractmethod
    async def diagnose(self, device: Device) -> dict[str, Any]: ...

    @abstractmethod
    async def get_metadata(self, device: Device) -> dict[str, Any]: ...

    @abstractmethod
    async def report_health(self, device: Device) -> dict[str, Any]: ...


class SimulatedDeviceAdapter(DeviceAdapter):
    """Executes all operations against real PyModbus SimDevice TCP/RTU servers."""

    async def connect(self, device: Device) -> dict[str, Any]:
        managed = await modbus_runtime.start_server(
            device_id=device.id,
            protocol=device.protocol,
            host=device.host,
            port=device.port,
            unit_id=device.unit_id,
            baud_rate=device.baud_rate,
            parity=device.parity,
            stop_bits=device.stop_bits,
        )
        device.port = managed.port
        if managed.serial_pair:
            device.serial_port = managed.serial_pair.client_port
        device.status = "simulated_running"
        return {"connected": True, "source_mode": "simulated", "port": device.port, "serial_port": device.serial_port}

    async def disconnect(self, device: Device) -> dict[str, Any]:
        await modbus_runtime.stop_server(device.id)
        device.status = "disconnected"
        return {"connected": False, "status": "disconnected"}

    async def read(self, device: Device, register_type: str, address: int, count: int) -> dict[str, Any]:
        proto = "rtu" if device.protocol == "modbus_rtu" else "tcp"
        res = await modbus_runtime.execute_client_operation(
            protocol=proto,
            host=device.host,
            port=device.port,
            serial_port=device.serial_port,
            baud_rate=device.baud_rate,
            parity=device.parity,
            stop_bits=device.stop_bits,
            unit_id=device.unit_id,
            register_type=register_type,
            operation="read",
            address=address,
            count=count,
        )
        res["is_simulated"] = True
        return res

    async def write(self, device: Device, register_type: str, address: int, value: int | bool) -> dict[str, Any]:
        proto = "rtu" if device.protocol == "modbus_rtu" else "tcp"
        res = await modbus_runtime.execute_client_operation(
            protocol=proto,
            host=device.host,
            port=device.port,
            serial_port=device.serial_port,
            baud_rate=device.baud_rate,
            parity=device.parity,
            stop_bits=device.stop_bits,
            unit_id=device.unit_id,
            register_type=register_type,
            operation="write",
            address=address,
            count=1,
            values=[value],
        )
        res["is_simulated"] = True
        return res

    async def discover(self, device: Device) -> dict[str, Any]:
        return {
            "source_mode": "simulated",
            "protocol": device.protocol,
            "registers_discovered": len(device.register_map_json),
            "register_map": device.register_map_json,
        }

    async def monitor(self, device: Device) -> dict[str, Any]:
        m = modbus_runtime.get(device.id)
        return {
            "source_mode": "simulated",
            "active": m is not None,
            "recent_frames": m.recent_frames[-20:] if m else [],
        }

    async def diagnose(self, device: Device) -> dict[str, Any]:
        m = modbus_runtime.get(device.id)
        return {
            "source_mode": "simulated",
            "server_running": m is not None,
            "fault_mode": m.fault_mode if m else "stopped",
            "endpoint": device.serial_port if device.protocol == "modbus_rtu" else f"{device.host}:{device.port}",
        }

    async def get_metadata(self, device: Device) -> dict[str, Any]:
        return {
            "id": device.id,
            "name": device.name,
            "device_type": device.device_type,
            "protocol": device.protocol,
            "source_mode": "simulated",
            "is_simulated": True,
        }

    async def report_health(self, device: Device) -> dict[str, Any]:
        return {"device_id": device.id, "status": device.status, "healthy": device.status == "simulated_running"}


class EdgeHardwareAdapter(DeviceAdapter):
    """Routes physical hardware commands exclusively through signed outbound-only Edge Agent queues."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _enqueue(
        self, device: Device, cmd_type: str, payload: dict[str, Any], approval_id: str | None = None
    ) -> dict[str, Any]:
        if not device.edge_agent_id:
            return {"queued": False, "error": "Device is not bound to an enrolled Edge Agent"}
        cmd = EdgeCommand(
            org_id=device.org_id,
            project_id=device.project_id,
            agent_id=device.edge_agent_id,
            device_id=device.id,
            command_type=cmd_type,
            payload_json=payload,
            signature=sign_edge_payload({"device_id": device.id, "command_type": cmd_type, **payload}),
            approval_id=approval_id,
            status="queued",
        )
        self.db.add(cmd)
        await self.db.flush()
        return {"queued": True, "command_id": cmd.id, "is_simulated": False, "status": "queued"}

    async def connect(self, device: Device) -> dict[str, Any]:
        return await self._enqueue(device, "connect_probe", {"host": device.host, "port": device.port, "unit_id": device.unit_id})

    async def disconnect(self, device: Device) -> dict[str, Any]:
        device.status = "disconnected"
        return {"connected": False, "source_mode": "physical_edge"}

    async def read(self, device: Device, register_type: str, address: int, count: int) -> dict[str, Any]:
        return await self._enqueue(
            device,
            "modbus_read",
            {"register_type": register_type, "address": address, "count": count, "unit_id": device.unit_id},
        )

    async def write(
        self, device: Device, register_type: str, address: int, value: int | bool, approval_id: str | None = None
    ) -> dict[str, Any]:
        return await self._enqueue(
            device,
            "modbus_write",
            {"register_type": register_type, "address": address, "value": value, "unit_id": device.unit_id},
            approval_id=approval_id,
        )

    async def discover(self, device: Device) -> dict[str, Any]:
        return await self._enqueue(device, "discover", {"protocol": device.protocol})

    async def monitor(self, device: Device) -> dict[str, Any]:
        return {"source_mode": "physical_edge", "edge_agent_id": device.edge_agent_id, "status": device.status}

    async def diagnose(self, device: Device) -> dict[str, Any]:
        return await self._enqueue(device, "rs485_diag", {"serial_port": device.serial_port, "baud_rate": device.baud_rate})

    async def get_metadata(self, device: Device) -> dict[str, Any]:
        return {
            "id": device.id,
            "name": device.name,
            "device_type": device.device_type,
            "protocol": device.protocol,
            "source_mode": "physical_edge",
            "is_simulated": False,
            "allow_physical_write": device.allow_physical_write,
        }

    async def report_health(self, device: Device) -> dict[str, Any]:
        return {
            "device_id": device.id,
            "source_mode": "physical_edge",
            "status": device.status,
            "healthy": device.status == "physical_connected",
        }


def get_device_adapter(device: Device, db: AsyncSession) -> DeviceAdapter:
    if device.source_mode == "physical_edge":
        return EdgeHardwareAdapter(db)
    return SimulatedDeviceAdapter()
