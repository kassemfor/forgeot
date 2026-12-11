"""Module 12 & Recommendation 3: Edge Gateway Control Plane, Internal CA mTLS Enrollment, Signed Config & Telemetry."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.metrics import EDGE_AGENTS_ONLINE, TELEMETRY_POINTS_INGESTED
from ..core.rbac import Permission
from ..core.security import (
    EdgeCertificateAuthority,
    hash_password,
    sign_edge_payload,
    verify_password,
)
from ..db.models import Device, EdgeAgent, EdgeCommand, TelemetryPoint
from ..db.session import get_db
from ..services.bootstrap import record_audit
from .deps import AuthContext, authorize_project, get_current_auth

router = APIRouter(tags=["edge gateway"])


class EdgeCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    site_name: str = "OT-DMZ-Site-01"
    allowlisted_subnets: list[str] = ["10.20.0.0/24"]


class EdgeEnrollRequest(BaseModel):
    agent_id: str
    enrollment_token: str
    software_version: str = "1.0.0"


class EdgeHeartbeatRequest(BaseModel):
    health: dict[str, Any] = Field(default_factory=dict)
    software_version: str = "1.0.0"


class EdgeTelemetryBatch(BaseModel):
    points: list[dict[str, Any]]  # [{device_id, metric_name, value, unit}]


class EdgeCommandResultPayload(BaseModel):
    status: str  # completed | failed
    result: dict[str, Any] = Field(default_factory=dict)


class EdgeConfigUpdateRequest(BaseModel):
    polling_interval_ms: int = 1000
    read_only_mode: bool = True
    device_allowlist: list[str] = Field(default_factory=list)


async def _authenticate_edge_agent(
    agent_id: str,
    x_edge_secret: str | None,
    x_cert_fingerprint: str | None,
    db: AsyncSession,
) -> EdgeAgent:
    res = await db.execute(select(EdgeAgent).where(EdgeAgent.id == agent_id))
    agent = res.scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="Edge agent not found")
    if agent.revoked or agent.status == "revoked":
        raise HTTPException(status_code=403, detail="Edge agent certificate/credentials revoked")
    if not x_edge_secret or not agent.agent_secret_hash or not verify_password(x_edge_secret, agent.agent_secret_hash):
        raise HTTPException(status_code=401, detail="Invalid edge agent credentials")
    if agent.cert_fingerprint and x_cert_fingerprint and x_cert_fingerprint != agent.cert_fingerprint:
        raise HTTPException(status_code=401, detail="mTLS certificate fingerprint mismatch")
    return agent


@router.get("/projects/{project_id}/edge-agents")
async def list_edge_agents(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    res = await db.execute(
        select(EdgeAgent).where(EdgeAgent.project_id == project_id).order_by(EdgeAgent.created_at.desc())
    )
    return [
        {
            "id": a.id,
            "name": a.name,
            "site_name": a.site_name,
            "status": a.status,
            "revoked": a.revoked,
            "cert_serial": a.cert_serial,
            "cert_fingerprint": a.cert_fingerprint,
            "software_version": a.software_version,
            "config_version": a.config_version,
            "config": a.config_json,
            "config_signature": a.config_signature,
            "last_heartbeat_at": a.last_heartbeat_at.isoformat() if a.last_heartbeat_at else None,
            "health": a.health_json,
        }
        for a in res.scalars().all()
    ]


@router.post("/projects/{project_id}/edge-agents", status_code=status.HTTP_201_CREATED)
async def register_edge_agent(
    project_id: str,
    payload: EdgeCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Create an Edge Agent enrollment slot with a one-time enrollment token and signed config."""
    project, _ = await authorize_project(project_id, auth, db, Permission.EDGE_MANAGE)
    enroll_token = f"fge_{secrets.token_urlsafe(24)}"
    cfg = {
        "read_only_mode": True,
        "polling_interval_ms": 1000,
        "allowlisted_subnets": payload.allowlisted_subnets,
        "device_allowlist": [],
    }
    agent = EdgeAgent(
        org_id=project.org_id,
        project_id=project_id,
        name=payload.name.strip(),
        site_name=payload.site_name.strip(),
        enrollment_token_hash=hash_password(enroll_token),
        status="pending_enrollment",
        config_json=cfg,
        config_signature=sign_edge_payload(cfg),
    )
    db.add(agent)
    await record_audit(
        db,
        action="edge.agent_registered",
        resource_type="edge_agent",
        resource_id=agent.id,
        org_id=project.org_id,
        project_id=project_id,
        user_id=auth.user.id,
    )
    await db.commit()
    return {
        "id": agent.id,
        "name": agent.name,
        "status": agent.status,
        "enrollment_token": enroll_token,
        "config_signature": agent.config_signature,
    }


@router.put("/edge-agents/{agent_id}/config")
async def update_edge_config(
    agent_id: str,
    payload: EdgeConfigUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    agent = (await db.execute(select(EdgeAgent).where(EdgeAgent.id == agent_id))).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="Edge agent not found")
    await authorize_project(agent.project_id, auth, db, Permission.EDGE_MANAGE)
    cfg = {
        **agent.config_json,
        "polling_interval_ms": payload.polling_interval_ms,
        "read_only_mode": payload.read_only_mode,
        "device_allowlist": payload.device_allowlist,
    }
    agent.config_json = cfg
    agent.config_version += 1
    agent.config_signature = sign_edge_payload(cfg)
    await db.commit()
    return {"id": agent.id, "config_version": agent.config_version, "config_signature": agent.config_signature}


@router.post("/edge-agents/{agent_id}/revoke")
async def revoke_edge_agent(
    agent_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Emergency revocation of Edge Agent certificate/secret and immediate lock of bound devices."""
    agent = (await db.execute(select(EdgeAgent).where(EdgeAgent.id == agent_id))).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=404, detail="Edge agent not found")
    await authorize_project(agent.project_id, auth, db, Permission.EDGE_MANAGE)
    agent.revoked = True
    agent.status = "revoked"
    devs = (await db.execute(select(Device).where(Device.edge_agent_id == agent.id))).scalars().all()
    for d in devs:
        d.allow_physical_write = False
        d.status = "unauthorized"
    await record_audit(
        db,
        action="edge.emergency_revoke",
        resource_type="edge_agent",
        resource_id=agent.id,
        org_id=agent.org_id,
        project_id=agent.project_id,
        user_id=auth.user.id,
        severity="critical",
    )
    await db.commit()
    return {"id": agent.id, "status": "revoked", "devices_locked": len(devs)}


# ---------------------------------------------------------------------------
# Outbound Edge Agent Protocol Endpoints (Agent -> ForgeOT Control Plane)
# ---------------------------------------------------------------------------
@router.post("/edge-agent/enroll")
async def enroll_edge_agent(payload: EdgeEnrollRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    agent = (await db.execute(select(EdgeAgent).where(EdgeAgent.id == payload.agent_id))).scalar_one_or_none()
    if agent is None or agent.revoked:
        raise HTTPException(status_code=403, detail="Unauthorized edge agent")
    if not verify_password(payload.enrollment_token, agent.enrollment_token_hash):
        raise HTTPException(status_code=401, detail="Invalid enrollment token")

    ca = EdgeCertificateAuthority()
    bundle = ca.issue_agent_certificate(agent.id, agent.org_id)
    agent_secret = f"fgs_{secrets.token_urlsafe(32)}"

    agent.agent_secret_hash = hash_password(agent_secret)
    agent.cert_serial = bundle["serial_number"]
    agent.cert_fingerprint = bundle["fingerprint_sha256"]
    agent.status = "online"
    agent.software_version = payload.software_version
    agent.last_heartbeat_at = datetime.now(UTC)

    await record_audit(
        db,
        action="edge.agent_enrolled",
        resource_type="edge_agent",
        resource_id=agent.id,
        org_id=agent.org_id,
        project_id=agent.project_id,
        details={"cert_serial": agent.cert_serial},
    )
    await db.commit()
    EDGE_AGENTS_ONLINE.inc()

    return {
        "agent_id": agent.id,
        "agent_secret": agent_secret,
        "certificate_pem": bundle["certificate_pem"],
        "private_key_pem": bundle["private_key_pem"],
        "ca_cert_pem": bundle["ca_cert_pem"],
        "cert_fingerprint": bundle["fingerprint_sha256"],
        "config": agent.config_json,
        "config_signature": agent.config_signature,
        "config_version": agent.config_version,
    }


@router.post("/edge-agent/{agent_id}/heartbeat")
async def edge_heartbeat(
    agent_id: str,
    payload: EdgeHeartbeatRequest,
    x_edge_secret: str | None = Header(default=None),
    x_cert_fingerprint: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    agent = await _authenticate_edge_agent(agent_id, x_edge_secret, x_cert_fingerprint, db)
    agent.status = "online"
    agent.last_heartbeat_at = datetime.now(UTC)
    agent.health_json = payload.health
    agent.software_version = payload.software_version
    await db.commit()
    return {
        "status": "ok",
        "config_version": agent.config_version,
        "config": agent.config_json,
        "config_signature": agent.config_signature,
    }


@router.post("/edge-agent/{agent_id}/telemetry")
async def ingest_edge_telemetry(
    agent_id: str,
    payload: EdgeTelemetryBatch,
    x_edge_secret: str | None = Header(default=None),
    x_cert_fingerprint: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    agent = await _authenticate_edge_agent(agent_id, x_edge_secret, x_cert_fingerprint, db)
    accepted = 0
    for pt in payload.points:
        dev_id = pt.get("device_id")
        if not dev_id:
            continue
        dev = (
            await db.execute(select(Device).where(Device.id == dev_id, Device.edge_agent_id == agent.id))
        ).scalar_one_or_none()
        if dev is None:
            continue
        dev.status = "physical_connected"
        db.add(
            TelemetryPoint(
                org_id=agent.org_id,
                project_id=agent.project_id,
                device_id=dev.id,
                metric_name=str(pt.get("metric_name", "value")),
                value=float(pt.get("value", 0.0)),
                unit=str(pt.get("unit", "")),
                is_simulated=False,  # Physical hardware telemetry!
                quality="good",
            )
        )
        TELEMETRY_POINTS_INGESTED.labels(source_mode="physical_edge").inc()
        accepted += 1
    await db.commit()
    return {"accepted": accepted}


@router.get("/edge-agent/{agent_id}/commands/poll")
async def poll_edge_commands(
    agent_id: str,
    x_edge_secret: str | None = Header(default=None),
    x_cert_fingerprint: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    agent = await _authenticate_edge_agent(agent_id, x_edge_secret, x_cert_fingerprint, db)
    res = await db.execute(
        select(EdgeCommand).where(EdgeCommand.agent_id == agent.id, EdgeCommand.status == "queued")
    )
    cmds = list(res.scalars().all())
    for c in cmds:
        c.status = "dispatched"
    await db.commit()
    return [
        {
            "id": c.id,
            "device_id": c.device_id,
            "command_type": c.command_type,
            "payload": c.payload_json,
            "signature": c.signature,
            "approval_id": c.approval_id,
        }
        for c in cmds
    ]


@router.post("/edge-agent/{agent_id}/commands/{cmd_id}/result")
async def report_edge_command_result(
    agent_id: str,
    cmd_id: str,
    payload: EdgeCommandResultPayload,
    x_edge_secret: str | None = Header(default=None),
    x_cert_fingerprint: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    agent = await _authenticate_edge_agent(agent_id, x_edge_secret, x_cert_fingerprint, db)
    cmd = (
        await db.execute(select(EdgeCommand).where(EdgeCommand.id == cmd_id, EdgeCommand.agent_id == agent.id))
    ).scalar_one_or_none()
    if cmd is None:
        raise HTTPException(status_code=404, detail="Command not found")
    cmd.status = payload.status
    cmd.result_json = payload.result
    await db.commit()
    return {"id": cmd.id, "status": cmd.status}
