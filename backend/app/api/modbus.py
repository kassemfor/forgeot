"""Module 5: Modbus TCP & RTU / RS-485 Workbench REST API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.rbac import Permission
from ..db.models import Device, ModbusFrameLog
from ..db.session import get_db
from ..services.protocol_engine.service import (
    compute_modbus_crc16,
    decode_register_values,
    encode_register_value,
    export_register_map_csv,
    modbus_runtime,
    parse_register_map_csv,
    protocol_to_reference_address,
    reference_to_protocol_address,
)
from .deps import AuthContext, authorize_project, get_current_auth

router = APIRouter(tags=["modbus & rs485 workbench"])


class ModbusRequestPayload(BaseModel):
    device_id: str | None = None
    protocol: str = "tcp"  # tcp | rtu
    host: str = "127.0.0.1"
    port: int = 15100
    serial_port: str | None = None
    baud_rate: int = 9600
    parity: str = "N"
    stop_bits: int = 1
    unit_id: int = 1
    register_type: str = "holding_register"  # coil | discrete_input | input_register | holding_register
    operation: str = "read"  # read | write
    address: int = Field(default=0, ge=0, le=65535)
    is_reference_address: bool = False
    count: int = Field(default=4, ge=1, le=125)
    values: list[int | bool] = Field(default_factory=list)
    encode_value: float | None = None
    data_type: str = "uint16"
    byte_order: str = "ABCD"
    scale: float = 1.0
    offset: float = 0.0
    timeout_sec: float = 2.0
    retries: int = 1


class RegisterImportPayload(BaseModel):
    format: str = "csv"  # csv | json
    content: str


class AddressConvertPayload(BaseModel):
    register_type: str = "holding_register"
    protocol_address: int | None = None
    reference_address: int | None = None


@router.get("/projects/{project_id}/modbus/servers")
async def list_modbus_servers(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.MODBUS_READ)
    res = await db.execute(select(Device).where(Device.project_id == project_id))
    devs = {d.id: d for d in res.scalars().all()}
    out = []
    for srv in modbus_runtime.list_active():
        dev = devs.get(srv["device_id"])
        if dev is not None:
            out.append({**srv, "device_name": dev.name, "status": dev.status})
    return out


@router.post("/projects/{project_id}/modbus/devices/{device_id}/start")
async def start_modbus_simulator(
    project_id: str,
    device_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await authorize_project(project_id, auth, db, Permission.MODBUS_SIM_WRITE)
    res = await db.execute(select(Device).where(Device.id == device_id, Device.project_id == project_id))
    dev = res.scalar_one_or_none()
    if dev is None:
        raise HTTPException(status_code=404, detail="Device not found")
    if dev.source_mode != "simulated":
        raise HTTPException(status_code=400, detail="Only simulated devices can start local Modbus simulators")

    managed = await modbus_runtime.start_server(
        device_id=dev.id,
        protocol=dev.protocol,
        host=dev.host,
        port=dev.port,
        unit_id=dev.unit_id,
        baud_rate=dev.baud_rate,
        parity=dev.parity,
        stop_bits=dev.stop_bits,
    )
    dev.port = managed.port
    if managed.serial_pair:
        dev.serial_port = managed.serial_pair.client_port
    dev.status = "simulated_running"
    await db.commit()
    return {
        "device_id": dev.id,
        "protocol": dev.protocol,
        "host": dev.host,
        "port": dev.port,
        "serial_port": dev.serial_port,
        "unit_id": dev.unit_id,
        "status": dev.status,
    }


@router.post("/projects/{project_id}/modbus/devices/{device_id}/stop")
async def stop_modbus_simulator(
    project_id: str,
    device_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await authorize_project(project_id, auth, db, Permission.MODBUS_SIM_WRITE)
    res = await db.execute(select(Device).where(Device.id == device_id, Device.project_id == project_id))
    dev = res.scalar_one_or_none()
    if dev is None:
        raise HTTPException(status_code=404, detail="Device not found")
    await modbus_runtime.stop_server(device_id)
    dev.status = "disconnected"
    await db.commit()
    return {"device_id": device_id, "status": "disconnected"}


@router.post("/projects/{project_id}/modbus/execute")
async def execute_modbus_workbench(
    project_id: str,
    payload: ModbusRequestPayload,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    perm = Permission.MODBUS_SIM_WRITE if payload.operation == "write" else Permission.MODBUS_READ
    project, _ = await authorize_project(project_id, auth, db, perm)

    target_host = payload.host
    target_port = payload.port
    target_serial = payload.serial_port
    target_proto = payload.protocol
    target_unit = payload.unit_id
    baud_rate = payload.baud_rate
    parity = payload.parity
    stop_bits = payload.stop_bits

    if payload.device_id:
        d_res = await db.execute(
            select(Device).where(Device.id == payload.device_id, Device.project_id == project_id)
        )
        dev = d_res.scalar_one_or_none()
        if dev is None:
            raise HTTPException(status_code=404, detail="Device not found")
        if dev.source_mode == "physical_edge" and payload.operation == "write":
            raise HTTPException(
                status_code=403,
                detail="Direct Modbus write to physical devices is forbidden; use approved Device Inventory / Edge Gateway write gate.",
            )
        target_proto = "rtu" if dev.protocol == "modbus_rtu" else "tcp"
        target_host = dev.host
        target_port = dev.port
        target_serial = dev.serial_port
        target_unit = dev.unit_id
        baud_rate = dev.baud_rate
        parity = dev.parity
        stop_bits = dev.stop_bits

    reg_type = payload.register_type
    proto_addr = payload.address
    if payload.is_reference_address:
        reg_type, proto_addr = reference_to_protocol_address(payload.address)

    write_vals = list(payload.values)
    if payload.operation == "write" and payload.encode_value is not None and reg_type == "holding_register":
        write_vals = encode_register_value(
            payload.encode_value,
            payload.data_type,
            payload.byte_order,
            payload.scale,
            payload.offset,
        )

    result = await modbus_runtime.execute_client_operation(
        protocol=target_proto,
        host=target_host,
        port=target_port,
        serial_port=target_serial,
        baud_rate=baud_rate,
        parity=parity,
        stop_bits=stop_bits,
        unit_id=target_unit,
        register_type=reg_type,
        operation=payload.operation,
        address=proto_addr,
        count=payload.count,
        values=write_vals,
        timeout_sec=payload.timeout_sec,
        retries=payload.retries,
        data_type=payload.data_type,
        byte_order=payload.byte_order,
        scale=payload.scale,
        offset=payload.offset,
    )

    for fr in result.get("frames", []):
        db.add(
            ModbusFrameLog(
                org_id=project.org_id,
                project_id=project_id,
                device_id=payload.device_id,
                protocol=target_proto,
                direction=fr["direction"],
                raw_hex=fr["hex"],
                decoded_summary=f"{payload.operation.upper()} {reg_type}@{proto_addr} -> {result.get('decoded_value')}",
                crc_valid=bool(result.get("crc_valid", True)),
                error_code=result.get("error"),
                latency_ms=float(result.get("latency_ms", 0.0)),
            )
        )
    await db.commit()
    return result


@router.get("/projects/{project_id}/modbus/logs")
async def list_modbus_logs(
    project_id: str,
    device_id: str | None = None,
    limit: int = 100,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.MODBUS_READ)
    q = select(ModbusFrameLog).where(ModbusFrameLog.project_id == project_id)
    if device_id:
        q = q.where(ModbusFrameLog.device_id == device_id)
    res = await db.execute(q.order_by(ModbusFrameLog.created_at.desc()).limit(min(limit, 300)))
    return [
        {
            "id": l.id,
            "device_id": l.device_id,
            "protocol": l.protocol,
            "direction": l.direction,
            "raw_hex": l.raw_hex,
            "decoded_summary": l.decoded_summary,
            "crc_valid": l.crc_valid,
            "error_code": l.error_code,
            "latency_ms": l.latency_ms,
            "created_at": l.created_at.isoformat(),
        }
        for l in res.scalars().all()
    ]


@router.post("/modbus/tools/convert-address")
async def convert_modbus_address(payload: AddressConvertPayload) -> dict[str, Any]:
    if payload.reference_address is not None:
        rtype, paddr = reference_to_protocol_address(payload.reference_address)
        return {
            "register_type": rtype,
            "protocol_address": paddr,
            "reference_address": protocol_to_reference_address(rtype, paddr),
        }
    paddr = payload.protocol_address or 0
    return {
        "register_type": payload.register_type,
        "protocol_address": paddr,
        "reference_address": protocol_to_reference_address(payload.register_type, paddr),
    }


@router.post("/modbus/tools/crc16")
async def calculate_rtu_crc(hex_payload: str) -> dict[str, str]:
    clean = hex_payload.replace(" ", "").strip()
    raw = bytes.fromhex(clean)
    crc = compute_modbus_crc16(raw)
    return {"payload_hex": raw.hex(" "), "crc_hex": crc.hex(" "), "full_rtu_frame": (raw + crc).hex(" ")}


@router.post("/projects/{project_id}/modbus/devices/{device_id}/registers/import")
async def import_register_map(
    project_id: str,
    device_id: str,
    payload: RegisterImportPayload,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    import json

    await authorize_project(project_id, auth, db, Permission.MODBUS_SIM_WRITE)
    res = await db.execute(select(Device).where(Device.id == device_id, Device.project_id == project_id))
    dev = res.scalar_one_or_none()
    if dev is None:
        raise HTTPException(status_code=404, detail="Device not found")
    if payload.format.lower() == "csv":
        parsed = parse_register_map_csv(payload.content)
    else:
        parsed = json.loads(payload.content)
    dev.register_map_json = parsed
    await db.commit()
    return {"device_id": dev.id, "count": len(parsed), "register_map": parsed}


@router.get("/projects/{project_id}/modbus/devices/{device_id}/registers/export")
async def export_register_map(
    project_id: str,
    device_id: str,
    format: str = "csv",
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    import json

    await authorize_project(project_id, auth, db, Permission.MODBUS_READ)
    res = await db.execute(select(Device).where(Device.id == device_id, Device.project_id == project_id))
    dev = res.scalar_one_or_none()
    if dev is None:
        raise HTTPException(status_code=404, detail="Device not found")
    if format.lower() == "csv":
        return {"format": "csv", "content": export_register_map_csv(dev.register_map_json)}
    return {"format": "json", "content": json.dumps(dev.register_map_json, indent=2)}
