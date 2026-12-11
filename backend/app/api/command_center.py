"""Module 1: Engineering Command Center live telemetry & operations dashboard API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import (
    AlarmEvent,
    DefectItem,
    Device,
    DevTask,
    EdgeAgent,
    LinuxWorkspace,
    ModbusFrameLog,
    NetworkTopology,
    OrgMembership,
    Project,
    ProjectMembership,
    PythonWorkspace,
    TestRunRecord,
    VirtualFactory,
)
from ..db.session import get_db
from .deps import AuthContext, get_current_auth

router = APIRouter(tags=["command center"])


@router.get("/command-center/overview")
async def get_command_center_overview(
    org_id: str | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Return live aggregated metrics across all accessible projects (zero mock data)."""
    if auth.user.is_platform_admin:
        pq = select(Project)
        if org_id:
            pq = pq.where(Project.org_id == org_id)
        projects = (await db.execute(pq.order_by(Project.updated_at.desc()))).scalars().all()
    else:
        org_q = select(OrgMembership).where(OrgMembership.user_id == auth.user.id)
        if org_id:
            org_q = org_q.where(OrgMembership.org_id == org_id)
        org_mems = (await db.execute(org_q)).scalars().all()
        org_roles = {m.org_id: m.role for m in org_mems}
        pm_ids = {
            pm.project_id
            for pm in (
                await db.execute(
                    select(ProjectMembership).where(ProjectMembership.user_id == auth.user.id)
                )
            ).scalars().all()
        }
        all_p = (
            await db.execute(
                select(Project).where(Project.org_id.in_(list(org_roles.keys()) or ["__none__"]))
            )
        ).scalars().all()
        projects = [
            p
            for p in all_p
            if p.id in pm_ids or org_roles.get(p.org_id) in {"org_admin", "platform_admin"}
        ]

    project_ids = [p.id for p in projects]
    if not project_ids:
        return {
            "projects": [],
            "counts": {
                "projects": 0,
                "python_workspaces": 0,
                "linux_workspaces_running": 0,
                "linux_workspaces_total": 0,
                "network_topologies": 0,
                "devices_total": 0,
                "devices_online": 0,
                "devices_faulted": 0,
                "factories_running": 0,
                "factories_total": 0,
                "edge_agents_online": 0,
                "edge_agents_total": 0,
                "tasks_total": 0,
                "tasks_done": 0,
                "open_defects": 0,
                "active_alarms": 0,
                "modbus_frames_24h": 0,
                "modbus_errors": 0,
            },
            "recent_test_runs": [],
            "active_alarms": [],
        }

    py_ws_count = (
        await db.execute(select(func.count()).select_from(PythonWorkspace).where(PythonWorkspace.project_id.in_(project_ids)))
    ).scalar_one()
    linux_all = (
        await db.execute(select(LinuxWorkspace).where(LinuxWorkspace.project_id.in_(project_ids)))
    ).scalars().all()
    net_count = (
        await db.execute(select(func.count()).select_from(NetworkTopology).where(NetworkTopology.project_id.in_(project_ids)))
    ).scalar_one()
    devices = (await db.execute(select(Device).where(Device.project_id.in_(project_ids)))).scalars().all()
    factories = (
        await db.execute(select(VirtualFactory).where(VirtualFactory.project_id.in_(project_ids)))
    ).scalars().all()
    agents = (
        await db.execute(select(EdgeAgent).where(EdgeAgent.project_id.in_(project_ids)))
    ).scalars().all()
    tasks = (await db.execute(select(DevTask).where(DevTask.project_id.in_(project_ids)))).scalars().all()
    open_defects = (
        await db.execute(
            select(func.count())
            .select_from(DefectItem)
            .where(DefectItem.project_id.in_(project_ids), DefectItem.status != "resolved")
        )
    ).scalar_one()
    alarms = (
        await db.execute(
            select(AlarmEvent)
            .where(AlarmEvent.project_id.in_(project_ids), AlarmEvent.status == "active")
            .order_by(AlarmEvent.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    modbus_total = (
        await db.execute(select(func.count()).select_from(ModbusFrameLog).where(ModbusFrameLog.project_id.in_(project_ids)))
    ).scalar_one()
    modbus_errors = (
        await db.execute(
            select(func.count())
            .select_from(ModbusFrameLog)
            .where(
                ModbusFrameLog.project_id.in_(project_ids),
                (ModbusFrameLog.crc_valid.is_(False)) | (ModbusFrameLog.error_code.is_not(None)),
            )
        )
    ).scalar_one()
    recent_tests = (
        await db.execute(
            select(TestRunRecord)
            .where(TestRunRecord.project_id.in_(project_ids))
            .order_by(TestRunRecord.created_at.desc())
            .limit(10)
        )
    ).scalars().all()

    return {
        "projects": [
            {
                "id": p.id,
                "org_id": p.org_id,
                "name": p.name,
                "status": p.status,
                "environment_mode": p.environment_mode,
                "updated_at": p.updated_at.isoformat(),
            }
            for p in projects
        ],
        "counts": {
            "projects": len(projects),
            "python_workspaces": py_ws_count,
            "linux_workspaces_running": sum(1 for lw in linux_all if lw.status == "running"),
            "linux_workspaces_total": len(linux_all),
            "network_topologies": net_count,
            "devices_total": len(devices),
            "devices_online": sum(1 for d in devices if d.status in {"simulated_running", "physical_connected"}),
            "devices_faulted": sum(1 for d in devices if d.status == "faulted"),
            "factories_running": sum(1 for f in factories if f.status == "running"),
            "factories_total": len(factories),
            "edge_agents_online": sum(1 for a in agents if a.status == "online" and not a.revoked),
            "edge_agents_total": len(agents),
            "tasks_total": len(tasks),
            "tasks_done": sum(1 for t in tasks if t.status == "done"),
            "open_defects": open_defects,
            "active_alarms": len(alarms),
            "modbus_frames_total": modbus_total,
            "modbus_errors": modbus_errors,
        },
        "recent_test_runs": [
            {
                "id": t.id,
                "project_id": t.project_id,
                "suite_name": t.suite_name,
                "test_type": t.test_type,
                "total_tests": t.total_tests,
                "passed_tests": t.passed_tests,
                "failed_tests": t.failed_tests,
                "status": t.status,
                "duration_ms": t.duration_ms,
                "created_at": t.created_at.isoformat(),
            }
            for t in recent_tests
        ],
        "active_alarms": [
            {
                "id": a.id,
                "project_id": a.project_id,
                "device_id": a.device_id,
                "severity": a.severity,
                "code": a.code,
                "message": a.message,
                "is_simulated": a.is_simulated,
                "created_at": a.created_at.isoformat(),
            }
            for a in alarms
        ],
    }
