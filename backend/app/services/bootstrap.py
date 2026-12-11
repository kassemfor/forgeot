"""Audit logging and bootstrapping helpers."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..core.rbac import Role
from ..core.security import hash_password, redact_secrets
from ..db.models import (
    AIProviderConfig,
    AuditLog,
    Organization,
    OrgMembership,
    SkillProfile,
    User,
)


async def record_audit(
    db: AsyncSession,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    org_id: str | None = None,
    project_id: str | None = None,
    user_id: str | None = None,
    severity: str = "info",
    details: dict[str, Any] | None = None,
) -> AuditLog:
    clean_details = {
        k: redact_secrets(v) if isinstance(v, str) else v
        for k, v in (details or {}).items()
    }
    entry = AuditLog(
        org_id=org_id,
        project_id=project_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        severity=severity,
        details_json=clean_details,
    )
    db.add(entry)
    await db.flush()
    return entry


async def ensure_bootstrap_data(db: AsyncSession) -> None:
    """Create initial Platform Admin and default ForgeOT Organization if none exist."""
    settings = get_settings()
    res = await db.execute(select(User).where(User.email == settings.bootstrap_admin_email))
    admin = res.scalar_one_or_none()
    if admin is None:
        admin = User(
            email=settings.bootstrap_admin_email,
            full_name="ForgeOT Platform Administrator",
            password_hash=hash_password(settings.bootstrap_admin_password),
            is_active=True,
            is_platform_admin=True,
            default_role=Role.PLATFORM_ADMIN.value,
        )
        db.add(admin)
        await db.flush()

    org_res = await db.execute(select(Organization).where(Organization.slug == "forgeot-enterprise"))
    org = org_res.scalar_one_or_none()
    if org is None:
        org = Organization(
            name="ForgeOT Enterprise Engineering",
            slug="forgeot-enterprise",
            deployment_mode="on_premises",
            settings_json={"allow_self_registration": True},
        )
        db.add(org)
        await db.flush()

        mem = OrgMembership(org_id=org.id, user_id=admin.id, role=Role.PLATFORM_ADMIN.value)
        db.add(mem)
        db.add(
            AIProviderConfig(
                org_id=org.id,
                provider=settings.default_ai_provider,
                model_name="forgeot-ot-engineer-v1",
            )
        )
        db.add(
            SkillProfile(
                org_id=org.id,
                user_id=admin.id,
                skills_json={
                    "python": 5,
                    "linux": 5,
                    "tcp_ip": 5,
                    "networking": 5,
                    "modbus": 5,
                    "rs485": 5,
                    "industrial_automation": 5,
                    "database_engineering": 5,
                    "api_development": 5,
                    "testing": 5,
                    "devops": 5,
                },
                max_concurrent_tasks=8,
            )
        )
        await record_audit(
            db,
            action="system.bootstrap",
            resource_type="organization",
            resource_id=org.id,
            org_id=org.id,
            user_id=admin.id,
            details={"message": "Initial administrator and enterprise organization created"},
        )
    await db.commit()
