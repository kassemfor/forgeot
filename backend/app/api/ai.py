"""Module 11: AI Engineering Assistant API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.rbac import Permission
from ..core.security import encrypt_secret
from ..db.models import AILog, AIProviderConfig
from ..db.session import get_db
from ..services.ai_engine.service import invoke_ai_assistant
from .deps import AuthContext, authorize_org, authorize_project, get_current_auth

router = APIRouter(tags=["ai engineering assistant"])


class AIChatRequest(BaseModel):
    project_id: str | None = None
    org_id: str
    prompt: str = Field(min_length=2, max_length=8000)
    task_kind: str = "chat"


class AIConfigUpdateRequest(BaseModel):
    provider: str = "local_deterministic"  # local_deterministic | openai | anthropic | ollama
    model_name: str = "forgeot-ot-engineer-v1"
    endpoint_url: str = ""
    api_key: str | None = None


@router.get("/orgs/{org_id}/ai/config")
async def get_ai_config(
    org_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await authorize_org(org_id, auth, db, Permission.AI_USE)
    cfg = (await db.execute(select(AIProviderConfig).where(AIProviderConfig.org_id == org_id))).scalar_one_or_none()
    if cfg is None:
        return {"provider": "local_deterministic", "model_name": "forgeot-ot-engineer-v1", "has_api_key": False}
    return {
        "provider": cfg.provider,
        "model_name": cfg.model_name,
        "endpoint_url": cfg.endpoint_url,
        "has_api_key": bool(cfg.encrypted_api_key),
    }


@router.put("/orgs/{org_id}/ai/config")
async def update_ai_config(
    org_id: str,
    payload: AIConfigUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await authorize_org(org_id, auth, db, Permission.ORG_MANAGE)
    cfg = (await db.execute(select(AIProviderConfig).where(AIProviderConfig.org_id == org_id))).scalar_one_or_none()
    if cfg is None:
        cfg = AIProviderConfig(
            org_id=org_id,
            provider=payload.provider,
            model_name=payload.model_name,
            endpoint_url=payload.endpoint_url,
            encrypted_api_key=encrypt_secret(payload.api_key) if payload.api_key else "",
        )
        db.add(cfg)
    else:
        cfg.provider = payload.provider
        cfg.model_name = payload.model_name
        cfg.endpoint_url = payload.endpoint_url
        if payload.api_key:
            cfg.encrypted_api_key = encrypt_secret(payload.api_key)
    await db.commit()
    return {"provider": cfg.provider, "model_name": cfg.model_name, "has_api_key": bool(cfg.encrypted_api_key)}


@router.post("/ai/assist")
async def assist_engineer(
    payload: AIChatRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    if payload.project_id:
        project, _ = await authorize_project(payload.project_id, auth, db, Permission.AI_USE)
        org_id = project.org_id
    else:
        await authorize_org(payload.org_id, auth, db, Permission.AI_USE)
        org_id = payload.org_id

    result = await invoke_ai_assistant(
        db,
        org_id=org_id,
        project_id=payload.project_id,
        prompt=payload.prompt,
        task_kind=payload.task_kind,
    )
    log_entry = AILog(
        org_id=org_id,
        project_id=payload.project_id,
        user_id=auth.user.id,
        provider=result["provider"],
        model_name=result["model_name"],
        task_kind=payload.task_kind,
        redacted_prompt=result["redacted_prompt"],
        redacted_response=result["response"],
        token_estimate=result["token_estimate"],
        requires_human_approval=result["requires_human_approval"],
    )
    db.add(log_entry)
    await db.commit()
    return {"log_id": log_entry.id, **result}


@router.get("/orgs/{org_id}/ai/logs")
async def list_ai_logs(
    org_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_org(org_id, auth, db, Permission.AI_USE)
    res = await db.execute(
        select(AILog).where(AILog.org_id == org_id).order_by(AILog.created_at.desc()).limit(50)
    )
    return [
        {
            "id": l.id,
            "project_id": l.project_id,
            "provider": l.provider,
            "model_name": l.model_name,
            "task_kind": l.task_kind,
            "redacted_prompt": l.redacted_prompt,
            "redacted_response": l.redacted_response,
            "token_estimate": l.token_estimate,
            "requires_human_approval": l.requires_human_approval,
            "created_at": l.created_at.isoformat(),
        }
        for l in res.scalars().all()
    ]
