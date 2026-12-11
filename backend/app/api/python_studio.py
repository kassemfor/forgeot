"""Module 2: Python Development Studio REST API."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..core.metrics import SANDBOX_EXECUTION_SECONDS
from ..core.rbac import Permission
from ..db.models import Device, PythonRunRecord, PythonWorkspace
from ..db.session import get_db
from ..services.bootstrap import record_audit
from ..services.python_studio.service import (
    PYTHON_TEMPLATES,
    delete_workspace_file,
    execute_in_sandbox,
    git_commit_all,
    git_create_or_checkout_branch,
    git_status_and_log,
    initialize_workspace_disk,
    list_workspace_files,
    read_workspace_file,
    write_workspace_file,
)
from .deps import AuthContext, authorize_project, get_current_auth

router = APIRouter(tags=["python studio"])


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    template: str = "modbus_client"
    network_policy: str = "project_sim"
    cpu_limit: str = "0.5"
    memory_limit: str = "256m"
    timeout_sec: int = Field(default=30, ge=5, le=120)


class SaveFileRequest(BaseModel):
    path: str
    content: str


class ExecuteRequest(BaseModel):
    entrypoint: str = "src/client.py"
    mode: str = "run"  # run | pytest | debug_trace | pip_install
    packages: list[str] = Field(default_factory=list)
    device_id: str | None = None
    extra_env: dict[str, str] = Field(default_factory=dict)


class GitCommitRequest(BaseModel):
    message: str = Field(min_length=2, max_length=255)


class GitBranchRequest(BaseModel):
    branch_name: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9._/-]+$")


async def _get_workspace(workspace_id: str, db: AsyncSession) -> PythonWorkspace:
    res = await db.execute(select(PythonWorkspace).where(PythonWorkspace.id == workspace_id))
    ws = res.scalar_one_or_none()
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Python workspace not found")
    return ws


@router.get("/python/templates")
async def get_python_templates(auth: AuthContext = Depends(get_current_auth)) -> list[dict[str, Any]]:
    return [
        {"id": key, "files": sorted(files.keys())}
        for key, files in PYTHON_TEMPLATES.items()
    ]


@router.get("/projects/{project_id}/python-workspaces")
async def list_python_workspaces(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.CODE_READ)
    res = await db.execute(
        select(PythonWorkspace)
        .where(PythonWorkspace.project_id == project_id)
        .order_by(PythonWorkspace.created_at.desc())
    )
    return [
        {
            "id": w.id,
            "name": w.name,
            "template": w.template,
            "current_branch": w.current_branch,
            "network_policy": w.network_policy,
            "cpu_limit": w.cpu_limit,
            "memory_limit": w.memory_limit,
            "timeout_sec": w.timeout_sec,
            "packages": w.packages_json,
            "created_at": w.created_at.isoformat(),
        }
        for w in res.scalars().all()
    ]


@router.post("/projects/{project_id}/python-workspaces", status_code=status.HTTP_201_CREATED)
async def create_python_workspace(
    project_id: str,
    payload: CreateWorkspaceRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.CODE_WRITE)
    settings = get_settings()
    ws = PythonWorkspace(
        org_id=project.org_id,
        project_id=project_id,
        name=payload.name.strip(),
        template=payload.template,
        workspace_path="",
        network_policy=payload.network_policy,
        cpu_limit=payload.cpu_limit,
        memory_limit=payload.memory_limit,
        timeout_sec=payload.timeout_sec,
        packages_json=["pymodbus>=3.16.3", "pyserial>=3.5", "pytest"],
    )
    db.add(ws)
    await db.flush()
    ws_dir = str((Path(settings.workspaces_root) / project_id / "python" / ws.id).resolve())
    ws.workspace_path = ws_dir
    initialize_workspace_disk(ws_dir, payload.template)
    await record_audit(
        db,
        action="python_workspace.create",
        resource_type="python_workspace",
        resource_id=ws.id,
        org_id=project.org_id,
        project_id=project_id,
        user_id=auth.user.id,
    )
    await db.commit()
    return {
        "id": ws.id,
        "name": ws.name,
        "template": ws.template,
        "current_branch": ws.current_branch,
        "network_policy": ws.network_policy,
        "files": list_workspace_files(ws.workspace_path),
    }


@router.get("/python-workspaces/{workspace_id}/files")
async def get_workspace_files(
    workspace_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    ws = await _get_workspace(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.CODE_READ)
    return list_workspace_files(ws.workspace_path)


@router.get("/python-workspaces/{workspace_id}/file")
async def get_workspace_file_content(
    workspace_id: str,
    path: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    ws = await _get_workspace(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.CODE_READ)
    return {"path": path, "content": read_workspace_file(ws.workspace_path, path)}


@router.put("/python-workspaces/{workspace_id}/file")
async def put_workspace_file_content(
    workspace_id: str,
    payload: SaveFileRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    ws = await _get_workspace(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.CODE_WRITE)
    write_workspace_file(ws.workspace_path, payload.path, payload.content)
    return {"status": "saved", "path": payload.path}


@router.delete("/python-workspaces/{workspace_id}/file")
async def remove_workspace_file(
    workspace_id: str,
    path: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    ws = await _get_workspace(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.CODE_WRITE)
    delete_workspace_file(ws.workspace_path, path)
    return {"status": "deleted", "path": path}


@router.post("/python-workspaces/{workspace_id}/execute")
async def execute_workspace(
    workspace_id: str,
    payload: ExecuteRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ws = await _get_workspace(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.CODE_EXECUTE)

    env_vars = dict(payload.extra_env)
    if payload.device_id:
        d_res = await db.execute(
            select(Device).where(Device.id == payload.device_id, Device.project_id == ws.project_id)
        )
        dev = d_res.scalar_one_or_none()
        if dev:
            env_vars["FORGEOT_MODBUS_HOST"] = dev.host
            env_vars["FORGEOT_MODBUS_PORT"] = str(dev.port)
            env_vars["FORGEOT_MODBUS_UNIT_ID"] = str(dev.unit_id)
            if dev.serial_port:
                env_vars["FORGEOT_SERIAL_PORT"] = dev.serial_port

    result = await execute_in_sandbox(
        workspace_path=ws.workspace_path,
        entrypoint=payload.entrypoint,
        mode=payload.mode,
        packages=payload.packages,
        env_vars=env_vars,
        cpu_limit=ws.cpu_limit,
        memory_limit=ws.memory_limit,
        timeout_sec=ws.timeout_sec,
        network_policy=ws.network_policy,
    )
    SANDBOX_EXECUTION_SECONDS.observe(result["duration_ms"] / 1000.0)

    if payload.mode == "pip_install" and result["exit_code"] == 0 and payload.packages:
        ws.packages_json = sorted(set([*ws.packages_json, *payload.packages]))

    run_rec = PythonRunRecord(
        org_id=ws.org_id,
        project_id=ws.project_id,
        workspace_id=ws.id,
        entrypoint=payload.entrypoint,
        run_mode=payload.mode,
        exit_code=result["exit_code"],
        stdout=result["stdout"],
        stderr=result["stderr"],
        duration_ms=result["duration_ms"],
        isolation_mode=result["isolation_mode"],
        executed_by=auth.user.id,
    )
    db.add(run_rec)
    await db.commit()
    return {"run_id": run_rec.id, **result}


@router.get("/python-workspaces/{workspace_id}/runs")
async def list_workspace_runs(
    workspace_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    ws = await _get_workspace(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.CODE_READ)
    res = await db.execute(
        select(PythonRunRecord)
        .where(PythonRunRecord.workspace_id == workspace_id)
        .order_by(PythonRunRecord.created_at.desc())
        .limit(25)
    )
    return [
        {
            "id": r.id,
            "entrypoint": r.entrypoint,
            "run_mode": r.run_mode,
            "exit_code": r.exit_code,
            "stdout": r.stdout,
            "stderr": r.stderr,
            "duration_ms": r.duration_ms,
            "isolation_mode": r.isolation_mode,
            "created_at": r.created_at.isoformat(),
        }
        for r in res.scalars().all()
    ]


@router.get("/python-workspaces/{workspace_id}/git")
async def get_workspace_git(
    workspace_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ws = await _get_workspace(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.CODE_READ)
    return git_status_and_log(ws.workspace_path)


@router.post("/python-workspaces/{workspace_id}/git/commit")
async def commit_workspace_git(
    workspace_id: str,
    payload: GitCommitRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ws = await _get_workspace(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.CODE_WRITE)
    sha = git_commit_all(ws.workspace_path, payload.message, auth.user.email)
    return {"commit_sha": sha, "git": git_status_and_log(ws.workspace_path)}


@router.post("/python-workspaces/{workspace_id}/git/branch")
async def switch_workspace_branch(
    workspace_id: str,
    payload: GitBranchRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ws = await _get_workspace(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.CODE_WRITE)
    branch = git_create_or_checkout_branch(ws.workspace_path, payload.branch_name)
    ws.current_branch = branch
    await db.commit()
    return {"branch": branch, "git": git_status_and_log(ws.workspace_path)}
