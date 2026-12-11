"""Module 8 & 9: Architecture Designer, ADRs, 10-Level Decomposition, and Approved Scaffold Generation API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.rbac import Permission
from ..db.models import (
    ArchitectureComponent,
    ArchitectureDecisionRecord,
    ArchitectureDiagram,
    PythonWorkspace,
    TraceabilityLink,
)
from ..db.session import get_db
from ..services.architecture_engine.service import (
    HIERARCHY_LEVELS,
    apply_approved_scaffold,
    preview_component_scaffold,
    synthesize_dsl_and_mermaid,
)
from ..services.bootstrap import record_audit
from .deps import AuthContext, authorize_project, get_current_auth

router = APIRouter(tags=["architecture & decomposition"])


class DiagramPayload(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    diagram_type: str = "c4_container"
    arch_domain: str = "software"
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    edges: list[dict[str, Any]] = Field(default_factory=list)


class ADRCreatePayload(BaseModel):
    adr_number: str = Field(min_length=2, max_length=32)
    title: str = Field(min_length=2, max_length=255)
    problem_statement: str
    proposed_solution: str
    alternatives: str = ""
    implications: str = ""
    security_considerations: str = ""
    dependencies: list[str] = Field(default_factory=list)
    linked_requirement_id: str | None = None


class ADRStatusPayload(BaseModel):
    status: str  # proposed | accepted | superseded | deprecated
    note: str = ""


class ComponentCreatePayload(BaseModel):
    parent_id: str | None = None
    hierarchy_level: str = "component"
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=255)
    business_purpose: str = ""
    technical_responsibility: str = ""
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    interfaces: list[dict[str, Any]] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    data_contracts: dict[str, Any] = Field(default_factory=dict)
    technology: str = "Python 3.13 / PyModbus"
    dev_requirements: str = ""
    test_requirements: str = ""
    acceptance_criteria: str = ""
    linked_adr_id: str | None = None
    linked_requirement_id: str | None = None


class ScaffoldRequest(BaseModel):
    workspace_id: str
    package_name: str = "forgeot_ot_app"
    component_ids: list[str] = Field(default_factory=list)
    approve_write: bool = False


@router.get("/architecture/hierarchy-levels")
async def get_hierarchy_levels() -> list[str]:
    return HIERARCHY_LEVELS


@router.get("/projects/{project_id}/architecture/diagrams")
async def list_diagrams(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.ARCH_READ)
    res = await db.execute(
        select(ArchitectureDiagram)
        .where(ArchitectureDiagram.project_id == project_id)
        .order_by(ArchitectureDiagram.updated_at.desc())
    )
    return [
        {
            "id": d.id,
            "name": d.name,
            "diagram_type": d.diagram_type,
            "arch_domain": d.arch_domain,
            "nodes": d.nodes_json,
            "edges": d.edges_json,
            "dsl_text": d.dsl_text,
            "mermaid_text": d.mermaid_text,
            "updated_at": d.updated_at.isoformat(),
        }
        for d in res.scalars().all()
    ]


@router.post("/projects/{project_id}/architecture/diagrams", status_code=status.HTTP_201_CREATED)
async def create_diagram(
    project_id: str,
    payload: DiagramPayload,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.ARCH_WRITE)
    dsl, mmd = synthesize_dsl_and_mermaid(payload.name, payload.diagram_type, payload.nodes, payload.edges)
    diag = ArchitectureDiagram(
        org_id=project.org_id,
        project_id=project_id,
        name=payload.name.strip(),
        diagram_type=payload.diagram_type,
        arch_domain=payload.arch_domain,
        nodes_json=payload.nodes,
        edges_json=payload.edges,
        dsl_text=dsl,
        mermaid_text=mmd,
    )
    db.add(diag)
    await db.commit()
    return {
        "id": diag.id,
        "name": diag.name,
        "diagram_type": diag.diagram_type,
        "arch_domain": diag.arch_domain,
        "nodes": diag.nodes_json,
        "edges": diag.edges_json,
        "dsl_text": diag.dsl_text,
        "mermaid_text": diag.mermaid_text,
    }


@router.get("/projects/{project_id}/adrs")
async def list_adrs(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.ARCH_READ)
    res = await db.execute(
        select(ArchitectureDecisionRecord)
        .where(ArchitectureDecisionRecord.project_id == project_id)
        .order_by(ArchitectureDecisionRecord.adr_number.asc())
    )
    return [
        {
            "id": a.id,
            "adr_number": a.adr_number,
            "title": a.title,
            "problem_statement": a.problem_statement,
            "proposed_solution": a.proposed_solution,
            "alternatives": a.alternatives,
            "implications": a.implications,
            "security_considerations": a.security_considerations,
            "dependencies": a.dependencies_json,
            "status": a.status,
            "approver_id": a.approver_id,
            "version": a.version,
            "history": a.history_json,
        }
        for a in res.scalars().all()
    ]


@router.post("/projects/{project_id}/adrs", status_code=status.HTTP_201_CREATED)
async def create_adr(
    project_id: str,
    payload: ADRCreatePayload,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.ARCH_WRITE)
    adr = ArchitectureDecisionRecord(
        org_id=project.org_id,
        project_id=project_id,
        adr_number=payload.adr_number.strip(),
        title=payload.title.strip(),
        problem_statement=payload.problem_statement,
        proposed_solution=payload.proposed_solution,
        alternatives=payload.alternatives,
        implications=payload.implications,
        security_considerations=payload.security_considerations,
        dependencies_json=payload.dependencies,
        status="proposed",
        version=1,
        history_json=[{"version": 1, "status": "proposed", "author": auth.user.email}],
    )
    db.add(adr)
    await db.flush()
    if payload.linked_requirement_id:
        db.add(
            TraceabilityLink(
                org_id=project.org_id,
                project_id=project_id,
                source_type="requirement",
                source_id=payload.linked_requirement_id,
                target_type="adr",
                target_id=adr.id,
                relationship="addressed_by",
            )
        )
    await db.commit()
    return {
        "id": adr.id,
        "adr_number": adr.adr_number,
        "title": adr.title,
        "status": adr.status,
        "version": adr.version,
    }


@router.post("/adrs/{adr_id}/decision")
async def decide_adr(
    adr_id: str,
    payload: ADRStatusPayload,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(ArchitectureDecisionRecord).where(ArchitectureDecisionRecord.id == adr_id))
    adr = res.scalar_one_or_none()
    if adr is None:
        raise HTTPException(status_code=404, detail="ADR not found")
    await authorize_project(adr.project_id, auth, db, Permission.ARCH_APPROVE)
    adr.status = payload.status
    adr.approver_id = auth.user.id
    adr.version += 1
    adr.history_json = [
        *adr.history_json,
        {"version": adr.version, "status": payload.status, "by": auth.user.email, "note": payload.note},
    ]
    await db.commit()
    return {"id": adr.id, "status": adr.status, "version": adr.version}


@router.get("/projects/{project_id}/architecture/components")
async def list_components(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.ARCH_READ)
    res = await db.execute(
        select(ArchitectureComponent)
        .where(ArchitectureComponent.project_id == project_id)
        .order_by(ArchitectureComponent.code.asc())
    )
    return [
        {
            "id": c.id,
            "parent_id": c.parent_id,
            "hierarchy_level": c.hierarchy_level,
            "code": c.code,
            "name": c.name,
            "business_purpose": c.business_purpose,
            "technical_responsibility": c.technical_responsibility,
            "inputs": c.inputs_json,
            "outputs": c.outputs_json,
            "interfaces": c.interfaces_json,
            "dependencies": c.dependencies_json,
            "data_contracts": c.data_contracts_json,
            "technology": c.technology,
            "dev_requirements": c.dev_requirements,
            "test_requirements": c.test_requirements,
            "acceptance_criteria": c.acceptance_criteria,
            "approval_status": c.approval_status,
        }
        for c in res.scalars().all()
    ]


@router.post("/projects/{project_id}/architecture/components", status_code=status.HTTP_201_CREATED)
async def create_component(
    project_id: str,
    payload: ComponentCreatePayload,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.ARCH_WRITE)
    comp = ArchitectureComponent(
        org_id=project.org_id,
        project_id=project_id,
        parent_id=payload.parent_id,
        hierarchy_level=payload.hierarchy_level if payload.hierarchy_level in HIERARCHY_LEVELS else "component",
        code=payload.code.strip(),
        name=payload.name.strip(),
        business_purpose=payload.business_purpose,
        technical_responsibility=payload.technical_responsibility,
        inputs_json=payload.inputs,
        outputs_json=payload.outputs,
        interfaces_json=payload.interfaces,
        dependencies_json=payload.dependencies,
        data_contracts_json=payload.data_contracts,
        technology=payload.technology,
        dev_requirements=payload.dev_requirements,
        test_requirements=payload.test_requirements,
        acceptance_criteria=payload.acceptance_criteria,
        approval_status="approved",  # Principal/Architect can immediately approve or refine
    )
    db.add(comp)
    await db.flush()
    if payload.linked_requirement_id:
        db.add(
            TraceabilityLink(
                org_id=project.org_id,
                project_id=project_id,
                source_type="requirement",
                source_id=payload.linked_requirement_id,
                target_type="component",
                target_id=comp.id,
                relationship="realized_by",
            )
        )
    if payload.linked_adr_id:
        db.add(
            TraceabilityLink(
                org_id=project.org_id,
                project_id=project_id,
                source_type="adr",
                source_id=payload.linked_adr_id,
                target_type="component",
                target_id=comp.id,
                relationship="governs",
            )
        )
    await db.commit()
    return {
        "id": comp.id,
        "code": comp.code,
        "name": comp.name,
        "hierarchy_level": comp.hierarchy_level,
        "approval_status": comp.approval_status,
    }


@router.post("/projects/{project_id}/architecture/scaffold")
async def generate_scaffold_from_architecture(
    project_id: str,
    payload: ScaffoldRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Generate Python package structure; writes to workspace ONLY if approve_write=True and caller holds ARCH_APPROVE."""
    perm = Permission.ARCH_APPROVE if payload.approve_write else Permission.ARCH_READ
    project, _ = await authorize_project(project_id, auth, db, perm)

    ws_res = await db.execute(
        select(PythonWorkspace).where(
            PythonWorkspace.id == payload.workspace_id,
            PythonWorkspace.project_id == project_id,
        )
    )
    ws = ws_res.scalar_one_or_none()
    if ws is None:
        raise HTTPException(status_code=404, detail="Target Python workspace not found")

    q = select(ArchitectureComponent).where(ArchitectureComponent.project_id == project_id)
    if payload.component_ids:
        q = q.where(ArchitectureComponent.id.in_(payload.component_ids))
    comps = (await db.execute(q)).scalars().all()
    if not comps:
        raise HTTPException(status_code=400, detail="No architecture components found to scaffold")

    comp_dicts = [
        {
            "id": c.id,
            "code": c.code,
            "name": c.name,
            "business_purpose": c.business_purpose,
            "technical_responsibility": c.technical_responsibility,
            "inputs": c.inputs_json,
            "outputs": c.outputs_json,
            "data_contracts": c.data_contracts_json,
        }
        for c in comps
    ]
    preview_files = preview_component_scaffold(payload.package_name, comp_dicts)
    if not payload.approve_write:
        return {
            "approved": False,
            "requires_human_approval": True,
            "preview_files": preview_files,
        }

    written = apply_approved_scaffold(ws.workspace_path, preview_files)
    await record_audit(
        db,
        action="architecture.scaffold_applied",
        resource_type="python_workspace",
        resource_id=ws.id,
        org_id=project.org_id,
        project_id=project_id,
        user_id=auth.user.id,
        details={"files_written": written},
    )
    await db.commit()
    return {"approved": True, "written_files": written}
