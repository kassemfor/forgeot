"""Module 4: Network Engineering Studio REST API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.rbac import Permission
from ..db.models import NetworkTopology
from ..db.session import get_db
from ..services.network_studio.service import (
    export_containerlab_yaml,
    run_live_network_probe,
    trace_path_and_firewall,
    validate_topology,
)
from .deps import AuthContext, authorize_project, get_current_auth

router = APIRouter(tags=["network studio"])


class TopologyPayload(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    links: list[dict[str, Any]] = Field(default_factory=list)
    vlans: list[dict[str, Any]] = Field(default_factory=list)
    firewall_rules: list[dict[str, Any]] = Field(default_factory=list)


class PathTraceRequest(BaseModel):
    source_id: str
    target_id: str
    protocol: str = "tcp"
    port: int = 502


class LiveProbeRequest(BaseModel):
    host: str
    port: int = Field(default=15100, ge=1, le=65535)
    protocol: str = "tcp"
    timeout_sec: float = Field(default=2.0, ge=0.2, le=10.0)


@router.get("/projects/{project_id}/networks")
async def list_topologies(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.NETWORK_READ)
    res = await db.execute(
        select(NetworkTopology)
        .where(NetworkTopology.project_id == project_id)
        .order_by(NetworkTopology.updated_at.desc())
    )
    return [
        {
            "id": t.id,
            "name": t.name,
            "nodes": t.nodes_json,
            "links": t.links_json,
            "vlans": t.vlans_json,
            "firewall_rules": t.firewall_rules_json,
            "validation_report": t.validation_report_json,
            "updated_at": t.updated_at.isoformat(),
        }
        for t in res.scalars().all()
    ]


@router.post("/projects/{project_id}/networks", status_code=status.HTTP_201_CREATED)
async def create_topology(
    project_id: str,
    payload: TopologyPayload,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.NETWORK_WRITE)
    report = validate_topology(payload.nodes, payload.links, payload.vlans, payload.firewall_rules)
    topo = NetworkTopology(
        org_id=project.org_id,
        project_id=project_id,
        name=payload.name.strip(),
        nodes_json=payload.nodes,
        links_json=payload.links,
        vlans_json=payload.vlans,
        firewall_rules_json=payload.firewall_rules,
        validation_report_json=report,
    )
    db.add(topo)
    await db.commit()
    return {
        "id": topo.id,
        "name": topo.name,
        "nodes": topo.nodes_json,
        "links": topo.links_json,
        "vlans": topo.vlans_json,
        "firewall_rules": topo.firewall_rules_json,
        "validation_report": report,
    }


@router.put("/networks/{topology_id}")
async def update_topology(
    topology_id: str,
    payload: TopologyPayload,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(NetworkTopology).where(NetworkTopology.id == topology_id))
    topo = res.scalar_one_or_none()
    if topo is None:
        raise HTTPException(status_code=404, detail="Topology not found")
    await authorize_project(topo.project_id, auth, db, Permission.NETWORK_WRITE)
    report = validate_topology(payload.nodes, payload.links, payload.vlans, payload.firewall_rules)
    topo.name = payload.name.strip()
    topo.nodes_json = payload.nodes
    topo.links_json = payload.links
    topo.vlans_json = payload.vlans
    topo.firewall_rules_json = payload.firewall_rules
    topo.validation_report_json = report
    await db.commit()
    return {
        "id": topo.id,
        "name": topo.name,
        "nodes": topo.nodes_json,
        "links": topo.links_json,
        "vlans": topo.vlans_json,
        "firewall_rules": topo.firewall_rules_json,
        "validation_report": report,
    }


@router.post("/networks/{topology_id}/trace")
async def trace_network_path(
    topology_id: str,
    payload: PathTraceRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(NetworkTopology).where(NetworkTopology.id == topology_id))
    topo = res.scalar_one_or_none()
    if topo is None:
        raise HTTPException(status_code=404, detail="Topology not found")
    await authorize_project(topo.project_id, auth, db, Permission.NETWORK_READ)
    return trace_path_and_firewall(
        topo.nodes_json,
        topo.links_json,
        topo.firewall_rules_json,
        payload.source_id,
        payload.target_id,
        payload.protocol,
        payload.port,
    )


@router.get("/networks/{topology_id}/export/containerlab")
async def export_network_clab(
    topology_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    res = await db.execute(select(NetworkTopology).where(NetworkTopology.id == topology_id))
    topo = res.scalar_one_or_none()
    if topo is None:
        raise HTTPException(status_code=404, detail="Topology not found")
    await authorize_project(topo.project_id, auth, db, Permission.NETWORK_READ)
    return {"yaml": export_containerlab_yaml(topo.name, topo.nodes_json, topo.links_json)}


@router.post("/projects/{project_id}/network-probe")
async def probe_live_host(
    project_id: str,
    payload: LiveProbeRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await authorize_project(project_id, auth, db, Permission.NETWORK_READ)
    return await run_live_network_probe(payload.host, payload.port, payload.protocol, payload.timeout_sec)
