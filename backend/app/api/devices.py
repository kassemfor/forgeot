"""Module 7: Device Inventory, Adapter Operations, and Physical OT Write Safety Gate API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.rbac import Permission
from ..db.models import Device, EdgeAgent, WriteApprovalRequest
from ..db.session import get_db
from ..services.bootstrap import record_audit
from ..services.device_management.service import EdgeHardwareAdapter, get_device_adapter
from .deps import AuthContext, authorize_project, get_current_auth

router = APIRouter(tags=["devices & safety controls"])


class DeviceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    device_type: str = "plc"
    protocol: str = "modbus_tcp"
    source_mode: str = "simulated"  # simulated | physical_edge
    host: str = "127.0.0.1"
    port: int = 15150
    serial_port: str | None = None
    baud_rate: int = 9600
    parity: str = "N"
    stop_bits: int = 1
    unit_id: int = 1
    edge_agent_id: str | None = None
    register_map: list[dict[str, Any]] = Field(default_factory=list)
    write_allowlist: list[int] = Field(default_factory=list)
    operating_limits: dict[str, Any] = Field(default_factory=dict)


class DeviceReadRequest(BaseModel):
    register_type: str = "holding_register"
    address: int = 0
    count: int = 4


class DeviceWriteRequest(BaseModel):
    register_type: str = "holding_register"
    address: int = 0
    value: float
    reason: str = "Operational adjustment"


class PhysicalSafetyConfigRequest(BaseModel):
    allow_physical_write: bool
    write_allowlist: list[int] = Field(default_factory=list)
    operating_limits: dict[str, Any] = Field(default_factory=dict)


def _serialize_device(d: Device) -> dict[str, Any]:
    return {
        "id": d.id,
        "project_id": d.project_id,
        "factory_id": d.factory_id,
        "edge_agent_id": d.edge_agent_id,
        "name": d.name,
        "device_type": d.device_type,
        "protocol": d.protocol,
        "source_mode": d.source_mode,
        "is_simulated": d.source_mode == "simulated",
        "status": d.status,
        "host": d.host,
        "port": d.port,
        "serial_port": d.serial_port,
        "baud_rate": d.baud_rate,
        "parity": d.parity,
        "stop_bits": d.stop_bits,
        "unit_id": d.unit_id,
        "register_map": d.register_map_json,
        "allow_physical_write": d.allow_physical_write,
        "write_allowlist": d.write_allowlist_json,
        "operating_limits": d.operating_limits_json,
        "updated_at": d.updated_at.isoformat(),
    }


@router.get("/projects/{project_id}/devices")
async def list_devices(
    project_id: str,
    source_mode: str | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    q = select(Device).where(Device.project_id == project_id)
    if source_mode:
        q = q.where(Device.source_mode == source_mode)
    res = await db.execute(q.order_by(Device.created_at.desc()))
    return [_serialize_device(d) for d in res.scalars().all()]


@router.post("/projects/{project_id}/devices", status_code=status.HTTP_201_CREATED)
async def create_device(
    project_id: str,
    payload: DeviceCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.PROJECT_WRITE)
    if payload.source_mode == "physical_edge":
        if not payload.edge_agent_id:
            raise HTTPException(
                status_code=400,
                detail="Physical devices must be bound to an enrolled Edge Agent (never exposed directly over WAN).",
            )
        ag_res = await db.execute(
            select(EdgeAgent).where(EdgeAgent.id == payload.edge_agent_id, EdgeAgent.project_id == project_id)
        )
        ag = ag_res.scalar_one_or_none()
        if ag is None or ag.revoked:
            raise HTTPException(status_code=403, detail="Unauthorized or revoked Edge Agent")

    dev = Device(
        org_id=project.org_id,
        project_id=project_id,
        edge_agent_id=payload.edge_agent_id,
        name=payload.name.strip(),
        device_type=payload.device_type,
        protocol=payload.protocol,
        source_mode=payload.source_mode,
        status="disconnected" if payload.source_mode == "simulated" else "unavailable",
        host=payload.host,
        port=payload.port,
        serial_port=payload.serial_port,
        baud_rate=payload.baud_rate,
        parity=payload.parity,
        stop_bits=payload.stop_bits,
        unit_id=payload.unit_id,
        register_map_json=payload.register_map,
        # Safety: read-only by default!
        allow_physical_write=False,
        write_allowlist_json=payload.write_allowlist,
        operating_limits_json=payload.operating_limits,
    )
    db.add(dev)
    await record_audit(
        db,
        action="device.create",
        resource_type="device",
        resource_id=dev.id,
        org_id=project.org_id,
        project_id=project_id,
        user_id=auth.user.id,
        details={"source_mode": dev.source_mode, "protocol": dev.protocol},
    )
    await db.commit()
    return _serialize_device(dev)


@router.post("/devices/{device_id}/adapter/read")
async def adapter_read(
    device_id: str,
    payload: DeviceReadRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(Device).where(Device.id == device_id))
    dev = res.scalar_one_or_none()
    if dev is None:
        raise HTTPException(status_code=404, detail="Device not found")
    await authorize_project(dev.project_id, auth, db, Permission.MODBUS_READ)
    adapter = get_device_adapter(dev, db)
    out = await adapter.read(dev, payload.register_type, payload.address, payload.count)
    await db.commit()
    return out


@router.post("/devices/{device_id}/adapter/write")
async def adapter_write(
    device_id: str,
    payload: DeviceWriteRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(Device).where(Device.id == device_id))
    dev = res.scalar_one_or_none()
    if dev is None:
        raise HTTPException(status_code=404, detail="Device not found")

    if dev.source_mode == "simulated":
        await authorize_project(dev.project_id, auth, db, Permission.MODBUS_SIM_WRITE)
        adapter = get_device_adapter(dev, db)
        val: int | bool = bool(payload.value) if payload.register_type == "coil" else int(payload.value)
        return await adapter.write(dev, payload.register_type, payload.address, val)

    # Physical Hardware Safety Gate (4-Factor Control)
    await authorize_project(dev.project_id, auth, db, Permission.OT_PHYSICAL_WRITE)
    if not dev.allow_physical_write:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Physical device is in Read-Only Safety Mode. Explicitly authorize physical writes first.",
        )
    if dev.write_allowlist_json and payload.address not in dev.write_allowlist_json:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Register address {payload.address} is not in the device write allowlist",
        )
    limits = dev.operating_limits_json or {}
    if "min" in limits and payload.value < float(limits["min"]):
        raise HTTPException(status_code=400, detail=f"Value {payload.value} below safe operating limit {limits['min']}")
    if "max" in limits and payload.value > float(limits["max"]):
        raise HTTPException(status_code=400, detail=f"Value {payload.value} exceeds safe operating limit {limits['max']}")

    if dev.edge_agent_id:
        ag = (await db.execute(select(EdgeAgent).where(EdgeAgent.id == dev.edge_agent_id))).scalar_one_or_none()
        if ag is None or ag.revoked:
            raise HTTPException(status_code=403, detail="Target Edge Agent is revoked or unauthorized")

    # Create pending human-approval write request rather than executing blindly
    req = WriteApprovalRequest(
        org_id=dev.org_id,
        project_id=dev.project_id,
        device_id=dev.id,
        requested_by=auth.user.id,
        function_code=5 if payload.register_type == "coil" else 6,
        register_address=payload.address,
        target_value=payload.value,
        reason=payload.reason,
        status="pending",
    )
    db.add(req)
    await record_audit(
        db,
        action="ot.physical_write_requested",
        resource_type="write_approval",
        resource_id=req.id,
        org_id=dev.org_id,
        project_id=dev.project_id,
        user_id=auth.user.id,
        severity="warning",
        details={"device_id": dev.id, "address": payload.address, "value": payload.value},
    )
    await db.commit()
    return {
        "approval_required": True,
        "approval_id": req.id,
        "status": "pending_human_approval",
        "message": "Physical write queued for authorized operator approval",
    }


@router.patch("/devices/{device_id}/safety")
async def configure_physical_safety(
    device_id: str,
    payload: PhysicalSafetyConfigRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(Device).where(Device.id == device_id))
    dev = res.scalar_one_or_none()
    if dev is None:
        raise HTTPException(status_code=404, detail="Device not found")
    await authorize_project(dev.project_id, auth, db, Permission.OT_APPROVE_WRITE)
    dev.allow_physical_write = payload.allow_physical_write
    dev.write_allowlist_json = payload.write_allowlist
    dev.operating_limits_json = payload.operating_limits
    await record_audit(
        db,
        action="ot.safety_policy_update",
        resource_type="device",
        resource_id=dev.id,
        org_id=dev.org_id,
        project_id=dev.project_id,
        user_id=auth.user.id,
        severity="warning",
        details={"allow_physical_write": dev.allow_physical_write, "allowlist": dev.write_allowlist_json},
    )
    await db.commit()
    return _serialize_device(dev)


@router.get("/projects/{project_id}/write-approvals")
async def list_write_approvals(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    res = await db.execute(
        select(WriteApprovalRequest)
        .where(WriteApprovalRequest.project_id == project_id)
        .order_by(WriteApprovalRequest.created_at.desc())
    )
    return [
        {
            "id": a.id,
            "device_id": a.device_id,
            "requested_by": a.requested_by,
            "approved_by": a.approved_by,
            "function_code": a.function_code,
            "register_address": a.register_address,
            "target_value": a.target_value,
            "reason": a.reason,
            "status": a.status,
            "created_at": a.created_at.isoformat(),
        }
        for a in res.scalars().all()
    ]


@router.post("/write-approvals/{approval_id}/{decision}")
async def decide_write_approval(
    approval_id: str,
    decision: str,  # approve | reject
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(WriteApprovalRequest).where(WriteApprovalRequest.id == approval_id))
    req = res.scalar_one_or_none()
    if req is None:
        raise HTTPException(status_code=404, detail="Write approval not found")
    await authorize_project(req.project_id, auth, db, Permission.OT_APPROVE_WRITE)
    if req.status != "pending":
        raise HTTPException(status_code=400, detail=f"Write request already {req.status}")

    dev = (await db.execute(select(Device).where(Device.id == req.device_id))).scalar_one()
    req.approved_by = auth.user.id
    if decision == "reject":
        req.status = "rejected"
        await db.commit()
        return {"id": req.id, "status": "rejected"}

    req.status = "approved"
    adapter = EdgeHardwareAdapter(db)
    rtype = "coil" if req.function_code == 5 else "holding_register"
    dispatch = await adapter.write(dev, rtype, req.register_address, int(req.target_value), approval_id=req.id)
    if dispatch.get("queued"):
        req.status = "dispatched"
    await record_audit(
        db,
        action="ot.physical_write_approved",
        resource_type="write_approval",
        resource_id=req.id,
        org_id=req.org_id,
        project_id=req.project_id,
        user_id=auth.user.id,
        severity="critical",
        details={"device_id": dev.id, "address": req.register_address, "value": req.target_value},
    )
    await db.commit()
    return {"id": req.id, "status": req.status, "edge_dispatch": dispatch}


@router.get("/devices/{device_id}/health")
async def device_health_diagnostics(
    device_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(Device).where(Device.id == device_id))
    dev = res.scalar_one_or_none()
    if dev is None:
        raise HTTPException(status_code=404, detail="Device not found")
    await authorize_project(dev.project_id, auth, db, Permission.PROJECT_READ)
    adapter = get_device_adapter(dev, db)
    return {
        "metadata": await adapter.get_metadata(dev),
        "health": await adapter.report_health(dev),
        "diagnostics": await adapter.diagnose(dev),
    }
