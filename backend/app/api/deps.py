"""FastAPI dependencies for authentication, tenant isolation, and project RBAC."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.rbac import Permission, has_permission
from ..core.security import decode_token
from ..db.models import OrgMembership, Project, ProjectMembership, RevokedToken, User
from ..db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    jti: str
    org_id: str | None = None
    org_role: str | None = None


async def _validate_token_str(token: str, db: AsyncSession) -> AuthContext:
    try:
        payload = decode_token(token)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        )
    user_id = payload.get("sub")
    jti = payload.get("jti", "")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")

    rev = await db.execute(select(RevokedToken).where(RevokedToken.jti == jti))
    if rev.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been revoked")

    res = await db.execute(select(User).where(User.id == user_id, User.is_active.is_(True)))
    user = res.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    return AuthContext(user=user, jti=jti)


async def get_current_auth(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    token_qs: str | None = Query(default=None, alias="token"),
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    token = creds.credentials if creds else token_qs
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return await _validate_token_str(token, db)


async def get_org_membership(
    org_id: str,
    auth: AuthContext,
    db: AsyncSession,
) -> OrgMembership | None:
    res = await db.execute(
        select(OrgMembership).where(
            OrgMembership.org_id == org_id,
            OrgMembership.user_id == auth.user.id,
        )
    )
    return res.scalar_one_or_none()


async def authorize_org(
    org_id: str,
    auth: AuthContext,
    db: AsyncSession,
    permission: Permission | None = None,
) -> str:
    """Verify user belongs to org_id (or is platform_admin) and holds permission."""
    mem = await get_org_membership(org_id, auth, db)
    if mem is None and not auth.user.is_platform_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-organization access denied")
    role_name = mem.role if mem else auth.user.default_role
    if permission and not has_permission(role_name, permission, auth.user.is_platform_admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied: {permission.value}",
        )
    return role_name


async def authorize_project(
    project_id: str,
    auth: AuthContext,
    db: AsyncSession,
    permission: Permission,
) -> tuple[Project, str]:
    """Load project, enforce tenant & project membership isolation, and check RBAC permission."""
    res = await db.execute(select(Project).where(Project.id == project_id))
    project = res.scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    if auth.user.is_platform_admin:
        return project, auth.user.default_role

    org_mem = await get_org_membership(project.org_id, auth, db)
    if org_mem is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-tenant project access denied")

    proj_res = await db.execute(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == auth.user.id,
        )
    )
    proj_mem = proj_res.scalar_one_or_none()

    # Org admins and engineering managers inherit org-level project visibility unless restricted
    effective_role = proj_mem.role if proj_mem else (
        org_mem.role if org_mem.role in {"org_admin", "platform_admin"} else None
    )
    if effective_role is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not a member of this project",
        )

    if not has_permission(effective_role, permission, False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{effective_role}' lacks permission '{permission.value}'",
        )
    return project, effective_role
