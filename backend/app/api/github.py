"""Backend-only GitHub REST API client + deterministic test double (zero frontend token exposure)."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.rbac import Permission
from ..core.security import decrypt_secret, encrypt_secret
from ..db.models import GitHubIntegrationConfig
from ..db.session import get_db
from .deps import AuthContext, authorize_project, get_current_auth

router = APIRouter(tags=["github integration"])


class GitHubConfigPayload(BaseModel):
    repo_full_name: str  # e.g. org/forgeot-water-plc
    access_token: str | None = None
    mode: str = "test_double"  # live_api | test_double
    default_branch: str = "main"


class GitHubIssueCreate(BaseModel):
    title: str
    body: str = ""
    labels: list[str] = ["forgeot"]


class GitHubPRCreate(BaseModel):
    title: str
    head: str
    base: str = "main"
    body: str = ""


async def _gh_request(
    cfg: GitHubIntegrationConfig,
    method: str,
    path: str,
    json_body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if cfg.mode == "test_double":
        state = dict(cfg.sync_state_json or {})
        issues = list(state.get("issues", []))
        pulls = list(state.get("pulls", []))
        branches = list(state.get("branches", [cfg.default_branch]))
        if method == "POST" and path.endswith("/issues"):
            num = len(issues) + 1
            item = {"number": num, "title": json_body["title"], "body": json_body.get("body", ""), "state": "open"}
            issues.append(item)
            state["issues"] = issues
            cfg.sync_state_json = state
            return item
        if method == "POST" and path.endswith("/pulls"):
            num = len(pulls) + 1
            pr = {
                "number": num,
                "title": json_body["title"],
                "head": {"ref": json_body["head"]},
                "base": {"ref": json_body["base"]},
                "state": "open",
                "checks": "passed",
            }
            pulls.append(pr)
            state["pulls"] = pulls
            cfg.sync_state_json = state
            return pr
        return {"issues": issues, "pulls": pulls, "branches": branches, "mode": "test_double"}

    token = decrypt_secret(cfg.encrypted_token)
    if not token:
        raise HTTPException(status_code=400, detail="GitHub token not configured for live_api mode")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    url = f"https://api.github.com/repos/{cfg.repo_full_name}{path}"
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.request(method, url, headers=headers, json=json_body)
        if resp.status_code >= 400:
            raise HTTPException(status_code=resp.status_code, detail=f"GitHub API error: {resp.text[:300]}")
        return resp.json()


@router.get("/projects/{project_id}/github")
async def get_github_status(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    res = await db.execute(select(GitHubIntegrationConfig).where(GitHubIntegrationConfig.project_id == project_id))
    cfg = res.scalar_one_or_none()
    if cfg is None:
        return {"configured": False}
    return {
        "configured": True,
        "repo_full_name": cfg.repo_full_name,
        "mode": cfg.mode,
        "default_branch": cfg.default_branch,
        "has_token": bool(cfg.encrypted_token),
        "sync_state": cfg.sync_state_json,
    }


@router.put("/projects/{project_id}/github")
async def configure_github(
    project_id: str,
    payload: GitHubConfigPayload,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.PROJECT_WRITE)
    res = await db.execute(select(GitHubIntegrationConfig).where(GitHubIntegrationConfig.project_id == project_id))
    cfg = res.scalar_one_or_none()
    if cfg is None:
        cfg = GitHubIntegrationConfig(
            org_id=project.org_id,
            project_id=project_id,
            repo_full_name=payload.repo_full_name.strip(),
            encrypted_token=encrypt_secret(payload.access_token) if payload.access_token else "",
            mode=payload.mode,
            default_branch=payload.default_branch,
            sync_state_json={"issues": [], "pulls": [], "branches": [payload.default_branch]},
        )
        db.add(cfg)
    else:
        cfg.repo_full_name = payload.repo_full_name.strip()
        cfg.mode = payload.mode
        cfg.default_branch = payload.default_branch
        if payload.access_token:
            cfg.encrypted_token = encrypt_secret(payload.access_token)
    project.github_repo = cfg.repo_full_name
    await db.commit()
    return {"configured": True, "repo_full_name": cfg.repo_full_name, "mode": cfg.mode, "has_token": bool(cfg.encrypted_token)}


@router.post("/projects/{project_id}/github/issues")
async def create_github_issue(
    project_id: str,
    payload: GitHubIssueCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await authorize_project(project_id, auth, db, Permission.TASK_WORK)
    cfg = (await db.execute(select(GitHubIntegrationConfig).where(GitHubIntegrationConfig.project_id == project_id))).scalar_one_or_none()
    if cfg is None:
        raise HTTPException(status_code=400, detail="Configure GitHub integration first")
    res = await _gh_request(cfg, "POST", "/issues", payload.model_dump())
    await db.commit()
    return res


@router.post("/projects/{project_id}/github/pulls")
async def create_github_pr(
    project_id: str,
    payload: GitHubPRCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await authorize_project(project_id, auth, db, Permission.TASK_WORK)
    cfg = (await db.execute(select(GitHubIntegrationConfig).where(GitHubIntegrationConfig.project_id == project_id))).scalar_one_or_none()
    if cfg is None:
        raise HTTPException(status_code=400, detail="Configure GitHub integration first")
    res = await _gh_request(cfg, "POST", "/pulls", payload.model_dump())
    await db.commit()
    return res
