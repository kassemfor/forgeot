"""Module 6 / Recommendation 1: Virtual Industrial Factory & Real-Time Telemetry WebSocket API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.rbac import Permission
from ..db.models import AlarmEvent, Device, TelemetryPoint, VirtualFactory
from ..db.session import get_db, get_session_factory
from ..services.bootstrap import record_audit
from ..services.protocol_engine.service import modbus_runtime
from ..services.simulation_engine.service import (
    SCENARIO_BLUEPRINTS,
    factory_manager,
    provision_factory_scenario,
)
from .deps import AuthContext, _validate_token_str, authorize_project, get_current_auth

router = APIRouter(tags=["virtual factory"])


class CreateFactoryRequest(BaseModel):
    scenario_type: str = "water_treatment"
    name: str | None = None


class UpdateFactoryGraphRequest(BaseModel):
    graph: dict[str, Any]


class FaultInjectRequest(BaseModel):
    fault_type: str  # disconnect | timeout | crc_error | invalid_register | overtemperature | pressure_alarm | pump_failure | sensor_failure | gateway_interruption
    device_id: str | None = None
    reason: str = "Engineering troubleshooting drill"


class FactorySpeedRequest(BaseModel):
    speed_multiplier: float = Field(ge=0.25, le=10.0)


@router.get("/factory/scenarios")
async def list_factory_scenarios(auth: AuthContext = Depends(get_current_auth)) -> list[dict[str, Any]]:
    return [
        {"id": k, "name": v["name"], "description": v["description"]}
        for k, v in SCENARIO_BLUEPRINTS.items()
    ]


@router.get("/projects/{project_id}/factories")
async def list_project_factories(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    res = await db.execute(
        select(VirtualFactory)
        .where(VirtualFactory.project_id == project_id)
        .order_by(VirtualFactory.created_at.desc())
    )
    return [
        {
            "id": f.id,
            "name": f.name,
            "scenario_type": f.scenario_type,
            "status": f.status,
            "speed_multiplier": f.speed_multiplier,
            "tick_count": f.tick_count,
            "process_state": f.process_state_json,
            "graph": f.graph_json,
            "active_faults": f.active_faults_json,
            "updated_at": f.updated_at.isoformat(),
        }
        for f in res.scalars().all()
    ]


@router.post("/projects/{project_id}/factories", status_code=status.HTTP_201_CREATED)
async def create_factory(
    project_id: str,
    payload: CreateFactoryRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.FACTORY_OPERATE)
    factory, devices = await provision_factory_scenario(
        db,
        org_id=project.org_id,
        project_id=project_id,
        scenario_type=payload.scenario_type,
        custom_name=payload.name,
    )
    await record_audit(
        db,
        action="factory.provision",
        resource_type="virtual_factory",
        resource_id=factory.id,
        org_id=project.org_id,
        project_id=project_id,
        user_id=auth.user.id,
        details={"scenario": payload.scenario_type, "device_count": len(devices)},
    )
    await db.commit()
    return {
        "id": factory.id,
        "name": factory.name,
        "scenario_type": factory.scenario_type,
        "status": factory.status,
        "process_state": factory.process_state_json,
        "graph": factory.graph_json,
        "devices": [
            {
                "id": d.id,
                "name": d.name,
                "protocol": d.protocol,
                "host": d.host,
                "port": d.port,
                "serial_port": d.serial_port,
                "unit_id": d.unit_id,
                "status": d.status,
            }
            for d in devices
        ],
    }


@router.put("/factories/{factory_id}/graph")
async def update_factory_graph(
    factory_id: str,
    payload: UpdateFactoryGraphRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(VirtualFactory).where(VirtualFactory.id == factory_id))
    factory = res.scalar_one_or_none()
    if factory is None:
        raise HTTPException(status_code=404, detail="Factory not found")
    await authorize_project(factory.project_id, auth, db, Permission.FACTORY_OPERATE)
    factory.graph_json = payload.graph
    await db.commit()
    return {"id": factory.id, "graph": factory.graph_json}


@router.post("/factories/{factory_id}/control/{action}")
async def control_factory(
    factory_id: str,
    action: str,  # start | pause | resume | stop | reset | step
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(VirtualFactory).where(VirtualFactory.id == factory_id))
    factory = res.scalar_one_or_none()
    if factory is None:
        raise HTTPException(status_code=404, detail="Factory not found")
    await authorize_project(factory.project_id, auth, db, Permission.FACTORY_OPERATE)

    if action in {"start", "resume"}:
        factory.status = "running"
        await db.commit()
        await factory_manager.start_factory(factory.id)
        snap = await factory_manager.step_once(factory.id)
        return {"id": factory.id, "status": "running", "snapshot": snap}
    elif action in {"pause", "stop"}:
        await factory_manager.stop_factory(factory.id)
        factory.status = "paused" if action == "pause" else "stopped"
        await db.commit()
        return {"id": factory.id, "status": factory.status}
    elif action == "step":
        snap = await factory_manager.step_once(factory.id)
        return {"id": factory.id, "status": factory.status, "snapshot": snap}
    elif action == "reset":
        await factory_manager.stop_factory(factory.id)
        bp = SCENARIO_BLUEPRINTS.get(factory.scenario_type, SCENARIO_BLUEPRINTS["water_treatment"])
        factory.status = "stopped"
        factory.tick_count = 0
        factory.process_state_json = dict(bp["initial_state"])
        factory.active_faults_json = []
        d_res = await db.execute(select(Device).where(Device.factory_id == factory.id))
        for d in d_res.scalars().all():
            modbus_runtime.set_fault(d.id, None)
            if d.source_mode == "simulated":
                d.status = "simulated_running"
        await db.commit()
        return {"id": factory.id, "status": "stopped", "process_state": factory.process_state_json}
    else:
        raise HTTPException(status_code=400, detail=f"Unknown factory control action: {action}")


@router.post("/factories/{factory_id}/speed")
async def set_factory_speed(
    factory_id: str,
    payload: FactorySpeedRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(VirtualFactory).where(VirtualFactory.id == factory_id))
    factory = res.scalar_one_or_none()
    if factory is None:
        raise HTTPException(status_code=404, detail="Factory not found")
    await authorize_project(factory.project_id, auth, db, Permission.FACTORY_OPERATE)
    factory.speed_multiplier = payload.speed_multiplier
    await db.commit()
    return {"id": factory.id, "speed_multiplier": factory.speed_multiplier}


@router.post("/factories/{factory_id}/faults/inject")
async def inject_fault(
    factory_id: str,
    payload: FaultInjectRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(VirtualFactory).where(VirtualFactory.id == factory_id))
    factory = res.scalar_one_or_none()
    if factory is None:
        raise HTTPException(status_code=404, detail="Factory not found")
    await authorize_project(factory.project_id, auth, db, Permission.FACTORY_OPERATE)

    d_res = await db.execute(select(Device).where(Device.factory_id == factory.id))
    devices = list(d_res.scalars().all())
    target_dev = (
        next((d for d in devices if d.id == payload.device_id), None)
        if payload.device_id
        else (devices[0] if devices else None)
    )

    if target_dev:
        if payload.fault_type in {"disconnect", "gateway_interruption"}:
            await modbus_runtime.stop_server(target_dev.id)
            target_dev.status = "faulted"
        elif payload.fault_type in {"timeout", "crc_error", "invalid_register"}:
            modbus_runtime.set_fault(target_dev.id, payload.fault_type)
            target_dev.status = "faulted"
        else:
            target_dev.status = "faulted"

    faults = [f for f in factory.active_faults_json if f.get("type") != payload.fault_type]
    faults.append({"type": payload.fault_type, "device_id": target_dev.id if target_dev else None, "active": True, "reason": payload.reason})
    factory.active_faults_json = faults

    db.add(
        AlarmEvent(
            org_id=factory.org_id,
            project_id=factory.project_id,
            device_id=target_dev.id if target_dev else None,
            severity="critical",
            code=f"FAULT_{payload.fault_type.upper()}",
            message=f"Fault injected ({payload.fault_type}): {payload.reason}",
            status="active",
            is_simulated=True,
        )
    )
    await record_audit(
        db,
        action="factory.fault_inject",
        resource_type="virtual_factory",
        resource_id=factory.id,
        org_id=factory.org_id,
        project_id=factory.project_id,
        user_id=auth.user.id,
        severity="warning",
        details={"fault_type": payload.fault_type, "device_id": target_dev.id if target_dev else None},
    )
    await db.commit()
    snap = await factory_manager.step_once(factory.id)
    return {"active_faults": factory.active_faults_json, "snapshot": snap}


@router.post("/factories/{factory_id}/faults/recover")
async def recover_faults(
    factory_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(VirtualFactory).where(VirtualFactory.id == factory_id))
    factory = res.scalar_one_or_none()
    if factory is None:
        raise HTTPException(status_code=404, detail="Factory not found")
    await authorize_project(factory.project_id, auth, db, Permission.FACTORY_OPERATE)

    factory.active_faults_json = []
    d_res = await db.execute(select(Device).where(Device.factory_id == factory.id))
    for d in d_res.scalars().all():
        modbus_runtime.set_fault(d.id, None)
        if d.source_mode == "simulated":
            if modbus_runtime.get(d.id) is None:
                managed = await modbus_runtime.start_server(
                    device_id=d.id,
                    protocol=d.protocol,
                    host=d.host,
                    port=d.port,
                    unit_id=d.unit_id,
                    baud_rate=d.baud_rate,
                    parity=d.parity,
                    stop_bits=d.stop_bits,
                )
                d.port = managed.port
                if managed.serial_pair:
                    d.serial_port = managed.serial_pair.client_port
            d.status = "simulated_running"

    a_res = await db.execute(
        select(AlarmEvent).where(AlarmEvent.project_id == factory.project_id, AlarmEvent.status == "active")
    )
    for al in a_res.scalars().all():
        al.status = "cleared"

    await record_audit(
        db,
        action="factory.recover",
        resource_type="virtual_factory",
        resource_id=factory.id,
        org_id=factory.org_id,
        project_id=factory.project_id,
        user_id=auth.user.id,
    )
    await db.commit()
    snap = await factory_manager.step_once(factory.id)
    return {"status": "recovered", "snapshot": snap}


@router.get("/projects/{project_id}/telemetry")
async def get_project_telemetry(
    project_id: str,
    metric_name: str | None = None,
    limit: int = 120,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    q = select(TelemetryPoint).where(TelemetryPoint.project_id == project_id)
    if metric_name:
        q = q.where(TelemetryPoint.metric_name == metric_name)
    res = await db.execute(q.order_by(TelemetryPoint.recorded_at.desc()).limit(min(limit, 500)))
    return [
        {
            "id": t.id,
            "device_id": t.device_id,
            "metric_name": t.metric_name,
            "value": t.value,
            "unit": t.unit,
            "is_simulated": t.is_simulated,
            "quality": t.quality,
            "recorded_at": t.recorded_at.isoformat(),
        }
        for t in res.scalars().all()
    ]


@router.get("/projects/{project_id}/alarms")
async def get_project_alarms(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    res = await db.execute(
        select(AlarmEvent)
        .where(AlarmEvent.project_id == project_id)
        .order_by(AlarmEvent.created_at.desc())
        .limit(100)
    )
    return [
        {
            "id": a.id,
            "device_id": a.device_id,
            "severity": a.severity,
            "code": a.code,
            "message": a.message,
            "status": a.status,
            "is_simulated": a.is_simulated,
            "created_at": a.created_at.isoformat(),
        }
        for a in res.scalars().all()
    ]


@router.websocket("/ws/factory/{project_id}")
async def factory_telemetry_ws(websocket: WebSocket, project_id: str, token: str | None = None) -> None:
    if not token:
        await websocket.close(code=4401)
        return
    session_factory = get_session_factory()
    async with session_factory() as db:
        try:
            auth = await _validate_token_str(token, db)
            await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
        except Exception:
            await websocket.close(code=4403)
            return

    await websocket.accept()
    factory_manager.register_ws(project_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        factory_manager.unregister_ws(project_id, websocket)
