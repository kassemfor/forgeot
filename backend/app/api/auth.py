"""Authentication, organization management, RBAC, invitations, and audit log endpoints."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..core.rbac import ROLE_PERMISSIONS, Permission, Role
from ..core.security import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)
from ..db.models import (
    AIProviderConfig,
    AuditLog,
    Organization,
    OrgInvitation,
    OrgMembership,
    RevokedToken,
    SkillProfile,
    User,
)
from ..db.session import get_db
from ..services.bootstrap import record_audit
from .deps import AuthContext, authorize_org, get_current_auth

router = APIRouter(tags=["auth & administration"])


class RegisterRequest(BaseModel):
    email: str = Field(min_length=4, max_length=255)
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    organization_name: str | None = None
    role: Role = Role.ENGINEERING_MANAGER
    invite_token: str | None = None


class LoginRequest(BaseModel):
    email: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class OrgCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    slug: str = Field(min_length=2, max_length=128, pattern=r"^[a-z0-9-]+$")
    deployment_mode: str = "on_premises"


class InviteRequest(BaseModel):
    email: str
    role: Role = Role.JUNIOR_DEVELOPER


class UpdateMemberRoleRequest(BaseModel):
    role: Role


def _serialize_user(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "is_platform_admin": user.is_platform_admin,
        "default_role": user.default_role,
        "created_at": user.created_at.isoformat(),
    }


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    email_norm = payload.email.strip().lower()
    existing = await db.execute(select(User).where(User.email == email_norm))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    # Never allow self-escalation to platform_admin on open registration
    safe_role = payload.role if payload.role != Role.PLATFORM_ADMIN else Role.ENGINEERING_MANAGER

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
        is_platform_admin=False,
        default_role=safe_role.value,
    )
    db.add(user)
    await db.flush()

    org: Organization | None = None
    assigned_role = safe_role.value

    if payload.invite_token:
        inv_res = await db.execute(
            select(OrgInvitation).where(
                OrgInvitation.invite_token == payload.invite_token,
                OrgInvitation.status == "pending",
            )
        )
        inv = inv_res.scalar_one_or_none()
        if inv is None or inv.email.lower() != email_norm:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid invitation token")
        org_res = await db.execute(select(Organization).where(Organization.id == inv.org_id))
        org = org_res.scalar_one()
        assigned_role = inv.role
        inv.status = "accepted"
    elif payload.organization_name:
        slug_base = "".join(c if c.isalnum() else "-" for c in payload.organization_name.lower()).strip("-")
        slug = f"{slug_base}-{secrets.token_hex(2)}"
        org = Organization(name=payload.organization_name.strip(), slug=slug)
        db.add(org)
        await db.flush()
        assigned_role = Role.ORG_ADMIN.value
        db.add(
            AIProviderConfig(
                org_id=org.id,
                provider=get_settings().default_ai_provider,
                model_name="forgeot-ot-engineer-v1",
            )
        )
    else:
        # Join default bootstrap org if open registration, or fail if none exists
        org_res = await db.execute(select(Organization).where(Organization.slug == "forgeot-enterprise"))
        org = org_res.scalar_one_or_none()
        if org is None:
            org = Organization(name=f"{payload.full_name}'s Organization", slug=f"org-{secrets.token_hex(3)}")
            db.add(org)
            await db.flush()
            assigned_role = Role.ORG_ADMIN.value

    db.add(OrgMembership(org_id=org.id, user_id=user.id, role=assigned_role))
    db.add(
        SkillProfile(
            org_id=org.id,
            user_id=user.id,
            skills_json={
                "python": 3,
                "linux": 3,
                "tcp_ip": 3,
                "networking": 2,
                "modbus": 3,
                "rs485": 2,
                "industrial_automation": 2,
                "database_engineering": 3,
                "api_development": 3,
                "testing": 3,
                "devops": 2,
            },
        )
    )
    await record_audit(
        db,
        action="user.register",
        resource_type="user",
        resource_id=user.id,
        org_id=org.id,
        user_id=user.id,
        details={"email": email_norm, "role": assigned_role},
    )
    await db.commit()

    access_token, _, exp = create_access_token(user.id, user.email, user.is_platform_admin)
    refresh_token, _, _ = create_access_token(
        user.id,
        user.email,
        user.is_platform_admin,
        token_type="refresh",
        expires_delta=timedelta(days=get_settings().refresh_token_days),
    )
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_at": exp.isoformat(),
        "user": _serialize_user(user),
        "organization": {"id": org.id, "name": org.name, "slug": org.slug, "role": assigned_role},
    }


@router.post("/auth/login")
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    email_norm = payload.email.strip().lower()
    res = await db.execute(select(User).where(User.email == email_norm))
    user = res.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")

    mem_res = await db.execute(
        select(OrgMembership, Organization)
        .join(Organization, Organization.id == OrgMembership.org_id)
        .where(OrgMembership.user_id == user.id)
    )
    orgs = [
        {"id": org.id, "name": org.name, "slug": org.slug, "role": mem.role}
        for mem, org in mem_res.all()
    ]

    await record_audit(
        db,
        action="user.login",
        resource_type="session",
        resource_id=user.id,
        org_id=orgs[0]["id"] if orgs else None,
        user_id=user.id,
        details={"email": user.email},
    )
    await db.commit()

    access_token, _, exp = create_access_token(user.id, user.email, user.is_platform_admin)
    refresh_token, _, _ = create_access_token(
        user.id,
        user.email,
        user.is_platform_admin,
        token_type="refresh",
        expires_delta=timedelta(days=get_settings().refresh_token_days),
    )
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_at": exp.isoformat(),
        "user": _serialize_user(user),
        "organizations": orgs,
    }


@router.post("/auth/refresh")
async def refresh_session(payload: RefreshRequest, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    try:
        decoded = decode_token(payload.refresh_token)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    if decoded.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Expected refresh token")
    jti = decoded.get("jti", "")
    rev = await db.execute(select(RevokedToken).where(RevokedToken.jti == jti))
    if rev.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked")

    res = await db.execute(select(User).where(User.id == decoded["sub"], User.is_active.is_(True)))
    user = res.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    access_token, _, exp = create_access_token(user.id, user.email, user.is_platform_admin)
    return {"access_token": access_token, "token_type": "bearer", "expires_at": exp.isoformat()}


@router.post("/auth/logout")
async def logout(auth: AuthContext = Depends(get_current_auth), db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    db.add(
        RevokedToken(
            jti=auth.jti,
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
    )
    await record_audit(
        db,
        action="user.logout",
        resource_type="session",
        resource_id=auth.jti,
        user_id=auth.user.id,
    )
    await db.commit()
    return {"status": "logged_out"}


@router.get("/auth/me")
async def get_me(auth: AuthContext = Depends(get_current_auth), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    mem_res = await db.execute(
        select(OrgMembership, Organization)
        .join(Organization, Organization.id == OrgMembership.org_id)
        .where(OrgMembership.user_id == auth.user.id)
    )
    orgs = [
        {
            "id": org.id,
            "name": org.name,
            "slug": org.slug,
            "role": mem.role,
            "permissions": sorted(
                p.value for p in ROLE_PERMISSIONS.get(Role(mem.role), set())
            )
            if mem.role in {r.value for r in Role}
            else [],
        }
        for mem, org in mem_res.all()
    ]
    return {"user": _serialize_user(auth.user), "organizations": orgs}


@router.get("/orgs")
async def list_organizations(
    auth: AuthContext = Depends(get_current_auth), db: AsyncSession = Depends(get_db)
) -> list[dict[str, Any]]:
    if auth.user.is_platform_admin:
        res = await db.execute(select(Organization))
        return [
            {
                "id": o.id,
                "name": o.name,
                "slug": o.slug,
                "deployment_mode": o.deployment_mode,
                "role": Role.PLATFORM_ADMIN.value,
            }
            for o in res.scalars().all()
        ]
    res = await db.execute(
        select(Organization, OrgMembership.role)
        .join(OrgMembership, OrgMembership.org_id == Organization.id)
        .where(OrgMembership.user_id == auth.user.id)
    )
    return [
        {"id": o.id, "name": o.name, "slug": o.slug, "deployment_mode": o.deployment_mode, "role": role}
        for o, role in res.all()
    ]


@router.post("/orgs", status_code=status.HTTP_201_CREATED)
async def create_organization(
    payload: OrgCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    existing = await db.execute(select(Organization).where(Organization.slug == payload.slug))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Organization slug already exists")
    org = Organization(
        name=payload.name.strip(),
        slug=payload.slug.strip(),
        deployment_mode=payload.deployment_mode,
    )
    db.add(org)
    await db.flush()
    db.add(OrgMembership(org_id=org.id, user_id=auth.user.id, role=Role.ORG_ADMIN.value))
    db.add(
        AIProviderConfig(
            org_id=org.id,
            provider=get_settings().default_ai_provider,
            model_name="forgeot-ot-engineer-v1",
        )
    )
    await record_audit(
        db,
        action="org.create",
        resource_type="organization",
        resource_id=org.id,
        org_id=org.id,
        user_id=auth.user.id,
    )
    await db.commit()
    return {"id": org.id, "name": org.name, "slug": org.slug, "deployment_mode": org.deployment_mode}


@router.get("/orgs/{org_id}/members")
async def list_org_members(
    org_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_org(org_id, auth, db, Permission.PROJECT_READ)
    res = await db.execute(
        select(OrgMembership, User)
        .join(User, User.id == OrgMembership.user_id)
        .where(OrgMembership.org_id == org_id)
    )
    return [
        {
            "membership_id": mem.id,
            "user_id": usr.id,
            "email": usr.email,
            "full_name": usr.full_name,
            "role": mem.role,
            "is_active": usr.is_active,
        }
        for mem, usr in res.all()
    ]


@router.post("/orgs/{org_id}/invitations", status_code=status.HTTP_201_CREATED)
async def create_invitation(
    org_id: str,
    payload: InviteRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await authorize_org(org_id, auth, db, Permission.USER_MANAGE)
    token = secrets.token_urlsafe(24)
    inv = OrgInvitation(
        org_id=org_id,
        email=payload.email.strip().lower(),
        role=payload.role.value,
        invite_token=token,
        invited_by=auth.user.id,
    )
    db.add(inv)
    await record_audit(
        db,
        action="org.invite",
        resource_type="invitation",
        resource_id=inv.id,
        org_id=org_id,
        user_id=auth.user.id,
        details={"email": inv.email, "role": inv.role},
    )
    await db.commit()
    return {"id": inv.id, "email": inv.email, "role": inv.role, "invite_token": token, "status": inv.status}


@router.patch("/orgs/{org_id}/members/{user_id}")
async def update_member_role(
    org_id: str,
    user_id: str,
    payload: UpdateMemberRoleRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await authorize_org(org_id, auth, db, Permission.USER_MANAGE)
    res = await db.execute(
        select(OrgMembership).where(OrgMembership.org_id == org_id, OrgMembership.user_id == user_id)
    )
    mem = res.scalar_one_or_none()
    if mem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")
    mem.role = payload.role.value
    await record_audit(
        db,
        action="org.member.role_change",
        resource_type="org_membership",
        resource_id=mem.id,
        org_id=org_id,
        user_id=auth.user.id,
        details={"target_user_id": user_id, "new_role": mem.role},
    )
    await db.commit()
    return {"user_id": user_id, "role": mem.role}


@router.get("/orgs/{org_id}/audit-logs")
async def get_audit_logs(
    org_id: str,
    limit: int = 100,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_org(org_id, auth, db, Permission.AUDIT_READ)
    res = await db.execute(
        select(AuditLog)
        .where(AuditLog.org_id == org_id)
        .order_by(AuditLog.created_at.desc())
        .limit(min(limit, 500))
    )
    return [
        {
            "id": log.id,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "project_id": log.project_id,
            "user_id": log.user_id,
            "severity": log.severity,
            "details": log.details_json,
            "created_at": log.created_at.isoformat(),
        }
        for log in res.scalars().all()
    ]


@router.get("/admin/roles")
async def list_roles(auth: AuthContext = Depends(get_current_auth)) -> list[dict[str, Any]]:
    return [
        {
            "role": r.value,
            "permissions": sorted(p.value for p in ROLE_PERMISSIONS[r]),
        }
        for r in Role
    ]
