"""Engineering projects, project memberships, requirements, and technical documentation API."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.rbac import Permission, Role
from ..db.models import (
    OrgMembership,
    Project,
    ProjectDocument,
    ProjectMembership,
    Requirement,
    User,
)
from ..db.session import get_db
from ..services.bootstrap import record_audit
from .deps import AuthContext, authorize_org, authorize_project, get_current_auth

router = APIRouter(tags=["projects & documentation"])


class ProjectCreateRequest(BaseModel):
    org_id: str
    name: str = Field(min_length=2, max_length=255)
    slug: str | None = None
    description: str = ""
    environment_mode: str = "simulation"
    github_repo: str | None = None


class ProjectMemberRequest(BaseModel):
    user_id: str
    role: Role = Role.JUNIOR_DEVELOPER


class RequirementCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    title: str = Field(min_length=2, max_length=255)
    description: str = ""
    category: str = "functional"
    priority: str = "high"
    acceptance_criteria: str = ""


class DocumentCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    doc_type: str = "engineering_spec"
    content_markdown: str = ""


def _serialize_project(p: Project, role: str | None = None) -> dict[str, Any]:
    return {
        "id": p.id,
        "org_id": p.org_id,
        "name": p.name,
        "slug": p.slug,
        "description": p.description,
        "status": p.status,
        "environment_mode": p.environment_mode,
        "github_repo": p.github_repo,
        "created_by": p.created_by,
        "created_at": p.created_at.isoformat(),
        "updated_at": p.updated_at.isoformat(),
        "user_role": role,
    }


@router.get("/projects")
async def list_projects(
    org_id: str | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    if auth.user.is_platform_admin:
        q = select(Project)
        if org_id:
            q = q.where(Project.org_id == org_id)
        res = await db.execute(q.order_by(Project.created_at.desc()))
        return [_serialize_project(p, Role.PLATFORM_ADMIN.value) for p in res.scalars().all()]

    # Only projects within organizations where the user is a member AND (is org_admin OR has ProjectMembership)
    org_q = select(OrgMembership).where(OrgMembership.user_id == auth.user.id)
    if org_id:
        org_q = org_q.where(OrgMembership.org_id == org_id)
    org_mems = (await db.execute(org_q)).scalars().all()
    if not org_mems:
        return []

    org_roles = {m.org_id: m.role for m in org_mems}
    pm_res = await db.execute(select(ProjectMembership).where(ProjectMembership.user_id == auth.user.id))
    proj_roles = {pm.project_id: pm.role for pm in pm_res.scalars().all()}

    p_res = await db.execute(
        select(Project)
        .where(Project.org_id.in_(list(org_roles.keys())))
        .order_by(Project.created_at.desc())
    )
    items: list[dict[str, Any]] = []
    for p in p_res.scalars().all():
        role = proj_roles.get(p.id)
        if role is None and org_roles.get(p.org_id) in {"org_admin", "platform_admin"}:
            role = org_roles[p.org_id]
        if role is not None:
            items.append(_serialize_project(p, role))
    return items


@router.post("/projects", status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    caller_role = await authorize_org(payload.org_id, auth, db, Permission.PROJECT_CREATE)
    raw_slug = payload.slug or "".join(
        c if c.isalnum() else "-" for c in payload.name.lower()
    ).strip("-")
    slug = f"{raw_slug}-{secrets.token_hex(2)}"

    project = Project(
        org_id=payload.org_id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description,
        environment_mode=payload.environment_mode,
        github_repo=payload.github_repo,
        created_by=auth.user.id,
        standards_json={
            "ot_security": "IEC 62443",
            "modbus_addressing": "zero_based_protocol_and_one_based_doc_ref",
            "python_version": "3.13",
        },
    )
    db.add(project)
    await db.flush()
    db.add(ProjectMembership(project_id=project.id, user_id=auth.user.id, role=caller_role))
    await record_audit(
        db,
        action="project.create",
        resource_type="project",
        resource_id=project.id,
        org_id=project.org_id,
        project_id=project.id,
        user_id=auth.user.id,
        details={"name": project.name, "mode": project.environment_mode},
    )
    await db.commit()
    return _serialize_project(project, caller_role)


@router.get("/projects/{project_id}")
async def get_project(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, role = await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    return _serialize_project(project, role)


@router.get("/projects/{project_id}/members")
async def list_project_members(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    res = await db.execute(
        select(ProjectMembership, User)
        .join(User, User.id == ProjectMembership.user_id)
        .where(ProjectMembership.project_id == project_id)
    )
    return [
        {
            "user_id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": pm.role,
        }
        for pm, u in res.all()
    ]


@router.post("/projects/{project_id}/members", status_code=status.HTTP_201_CREATED)
async def add_project_member(
    project_id: str,
    payload: ProjectMemberRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.USER_MANAGE)
    org_res = await db.execute(
        select(OrgMembership).where(
            OrgMembership.org_id == project.org_id,
            OrgMembership.user_id == payload.user_id,
        )
    )
    if org_res.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User must belong to the same organization before joining project",
        )
    existing = await db.execute(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == payload.user_id,
        )
    )
    pm = existing.scalar_one_or_none()
    if pm:
        pm.role = payload.role.value
    else:
        pm = ProjectMembership(project_id=project_id, user_id=payload.user_id, role=payload.role.value)
        db.add(pm)
    await db.commit()
    return {"project_id": project_id, "user_id": payload.user_id, "role": pm.role}


@router.get("/projects/{project_id}/requirements")
async def list_requirements(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    res = await db.execute(
        select(Requirement).where(Requirement.project_id == project_id).order_by(Requirement.code.asc())
    )
    return [
        {
            "id": r.id,
            "code": r.code,
            "title": r.title,
            "description": r.description,
            "category": r.category,
            "priority": r.priority,
            "status": r.status,
            "acceptance_criteria": r.acceptance_criteria,
            "created_at": r.created_at.isoformat(),
        }
        for r in res.scalars().all()
    ]


@router.post("/projects/{project_id}/requirements", status_code=status.HTTP_201_CREATED)
async def create_requirement(
    project_id: str,
    payload: RequirementCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.PROJECT_WRITE)
    req = Requirement(
        org_id=project.org_id,
        project_id=project_id,
        code=payload.code.strip(),
        title=payload.title.strip(),
        description=payload.description,
        category=payload.category,
        priority=payload.priority,
        acceptance_criteria=payload.acceptance_criteria,
    )
    db.add(req)
    await record_audit(
        db,
        action="requirement.create",
        resource_type="requirement",
        resource_id=req.id,
        org_id=project.org_id,
        project_id=project_id,
        user_id=auth.user.id,
        details={"code": req.code},
    )
    await db.commit()
    return {
        "id": req.id,
        "code": req.code,
        "title": req.title,
        "description": req.description,
        "category": req.category,
        "priority": req.priority,
        "status": req.status,
        "acceptance_criteria": req.acceptance_criteria,
    }


@router.get("/projects/{project_id}/documents")
async def list_documents(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    res = await db.execute(
        select(ProjectDocument)
        .where(ProjectDocument.project_id == project_id)
        .order_by(ProjectDocument.updated_at.desc())
    )
    return [
        {
            "id": d.id,
            "title": d.title,
            "doc_type": d.doc_type,
            "content_markdown": d.content_markdown,
            "version": d.version,
            "updated_at": d.updated_at.isoformat(),
        }
        for d in res.scalars().all()
    ]


@router.post("/projects/{project_id}/documents", status_code=status.HTTP_201_CREATED)
async def create_document(
    project_id: str,
    payload: DocumentCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.PROJECT_WRITE)
    doc = ProjectDocument(
        org_id=project.org_id,
        project_id=project_id,
        title=payload.title.strip(),
        doc_type=payload.doc_type,
        content_markdown=payload.content_markdown,
        author_id=auth.user.id,
    )
    db.add(doc)
    await db.commit()
    return {
        "id": doc.id,
        "title": doc.title,
        "doc_type": doc.doc_type,
        "content_markdown": doc.content_markdown,
        "version": doc.version,
        "updated_at": doc.updated_at.isoformat(),
    }
