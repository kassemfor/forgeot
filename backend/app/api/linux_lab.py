"""Module 3: Professional Linux Laboratory REST & Interactive PTY WebSocket API."""

from __future__ import annotations

import asyncio
import fcntl
import json
import os
import pty
import secrets
import signal
import struct
import termios
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..core.rbac import Permission
from ..db.models import LinuxWorkspace
from ..db.session import get_db, get_session_factory
from ..services.bootstrap import record_audit
from ..services.linux_lab.service import (
    LINUX_LAB_EXERCISES,
    create_and_start_container,
    exec_in_linux_container,
    inspect_linux_system,
    lifecycle_container,
    run_lab_verification,
    snapshot_container,
)
from .deps import AuthContext, _validate_token_str, authorize_project, get_current_auth

router = APIRouter(tags=["linux laboratory"])


class CreateLinuxWorkspaceRequest(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    cpu_limit: str = "1.0"
    memory_limit: str = "512m"
    active_lab_id: str | None = None


class ExecCommandRequest(BaseModel):
    command: str = Field(min_length=1, max_length=4000)
    timeout_sec: int = Field(default=20, ge=1, le=60)


class SnapshotRequest(BaseModel):
    label: str = Field(min_length=1, max_length=64)


async def _get_linux_ws(workspace_id: str, db: AsyncSession) -> LinuxWorkspace:
    res = await db.execute(select(LinuxWorkspace).where(LinuxWorkspace.id == workspace_id))
    ws = res.scalar_one_or_none()
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linux workspace not found")
    return ws


@router.get("/linux/labs")
async def list_linux_labs(auth: AuthContext = Depends(get_current_auth)) -> list[dict[str, Any]]:
    return LINUX_LAB_EXERCISES


@router.get("/projects/{project_id}/linux-workspaces")
async def list_linux_workspaces(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.LINUX_EXEC)
    res = await db.execute(
        select(LinuxWorkspace)
        .where(LinuxWorkspace.project_id == project_id)
        .order_by(LinuxWorkspace.created_at.desc())
    )
    return [
        {
            "id": w.id,
            "name": w.name,
            "distro": w.distro,
            "container_name": w.container_name,
            "container_id": w.container_id,
            "status": w.status,
            "cpu_limit": w.cpu_limit,
            "memory_limit": w.memory_limit,
            "snapshots": w.snapshots_json,
            "active_lab_id": w.active_lab_id,
            "created_at": w.created_at.isoformat(),
        }
        for w in res.scalars().all()
    ]


@router.post("/projects/{project_id}/linux-workspaces", status_code=status.HTTP_201_CREATED)
async def create_linux_workspace(
    project_id: str,
    payload: CreateLinuxWorkspaceRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.LINUX_MANAGE)
    cname = f"forgeot-lab-{secrets.token_hex(4)}"
    mount_dir = str((Path(get_settings().workspaces_root) / project_id / "linux" / cname).resolve())
    cid, cstatus = await create_and_start_container(
        container_name=cname,
        project_id=project_id,
        org_id=project.org_id,
        cpu_limit=payload.cpu_limit,
        memory_limit=payload.memory_limit,
        workspace_mount_dir=mount_dir,
    )
    ws = LinuxWorkspace(
        org_id=project.org_id,
        project_id=project_id,
        name=payload.name.strip(),
        distro="ubuntu-24.04",
        container_id=cid[:24],
        container_name=cname,
        status=cstatus,
        cpu_limit=payload.cpu_limit,
        memory_limit=payload.memory_limit,
        active_lab_id=payload.active_lab_id,
    )
    db.add(ws)
    await record_audit(
        db,
        action="linux_workspace.create",
        resource_type="linux_workspace",
        resource_id=ws.id,
        org_id=project.org_id,
        project_id=project_id,
        user_id=auth.user.id,
        details={"container_name": cname},
    )
    await db.commit()
    return {
        "id": ws.id,
        "name": ws.name,
        "distro": ws.distro,
        "container_name": ws.container_name,
        "container_id": ws.container_id,
        "status": ws.status,
        "snapshots": ws.snapshots_json,
        "active_lab_id": ws.active_lab_id,
    }


@router.post("/linux-workspaces/{workspace_id}/exec")
async def exec_linux_command(
    workspace_id: str,
    payload: ExecCommandRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ws = await _get_linux_ws(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.LINUX_EXEC)
    if ws.status != "running":
        raise HTTPException(status_code=400, detail="Linux container is not running")
    return await exec_in_linux_container(ws.container_name, payload.command, payload.timeout_sec)


@router.post("/linux-workspaces/{workspace_id}/lifecycle/{action}")
async def manage_linux_lifecycle(
    workspace_id: str,
    action: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ws = await _get_linux_ws(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.LINUX_MANAGE)
    new_status = await lifecycle_container(ws.container_name, action)
    if action == "remove":
        await db.delete(ws)
        await db.commit()
        return {"id": workspace_id, "status": "removed"}
    ws.status = new_status
    await db.commit()
    return {"id": workspace_id, "status": ws.status}


@router.post("/linux-workspaces/{workspace_id}/snapshot")
async def create_linux_snapshot(
    workspace_id: str,
    payload: SnapshotRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ws = await _get_linux_ws(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.LINUX_MANAGE)
    snap = await snapshot_container(ws.container_name, payload.label)
    ws.snapshots_json = [*ws.snapshots_json, snap]
    await db.commit()
    return {"snapshot": snap, "snapshots": ws.snapshots_json}


@router.get("/linux-workspaces/{workspace_id}/inspect")
async def get_linux_inspection(
    workspace_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ws = await _get_linux_ws(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.LINUX_EXEC)
    return await inspect_linux_system(ws.container_name)


@router.post("/linux-workspaces/{workspace_id}/labs/{lab_id}/verify")
async def verify_linux_lab(
    workspace_id: str,
    lab_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ws = await _get_linux_ws(workspace_id, db)
    await authorize_project(ws.project_id, auth, db, Permission.LINUX_EXEC)
    return await run_lab_verification(ws.container_name, lab_id)


@router.websocket("/ws/linux/{workspace_id}/terminal")
async def linux_pty_websocket(websocket: WebSocket, workspace_id: str, token: str | None = None) -> None:
    """Interactive PTY terminal streamed over WebSocket into a genuine Docker Ubuntu container."""
    if not token:
        await websocket.close(code=4401)
        return

    factory = get_session_factory()
    async with factory() as db:
        try:
            auth = await _validate_token_str(token, db)
            ws_rec = await _get_linux_ws(workspace_id, db)
            await authorize_project(ws_rec.project_id, auth, db, Permission.LINUX_EXEC)
            container_name = ws_rec.container_name
        except Exception:
            await websocket.close(code=4403)
            return

    await websocket.accept()
    master_fd, slave_fd = pty.openpty()
    proc = await asyncio.create_subprocess_exec(
        "docker",
        "exec",
        "-it",
        container_name,
        "/bin/bash",
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=slave_fd,
        preexec_fn=os.setsid,
    )
    os.close(slave_fd)

    loop = asyncio.get_running_loop()

    async def pty_to_ws() -> None:
        try:
            while True:
                data = await asyncio.to_thread(os.read, master_fd, 4096)
                if not data:
                    break
                await websocket.send_text(data.decode("utf-8", errors="replace"))
        except Exception:
            pass

    reader_task = asyncio.create_task(pty_to_ws())

    try:
        while True:
            msg = await websocket.receive_text()
            if msg.startswith("{") and '"resize"' in msg:
                try:
                    parsed = json.loads(msg)
                    cols = int(parsed["resize"].get("cols", 80))
                    rows = int(parsed["resize"].get("rows", 24))
                    winsize = struct.pack("HHHH", rows, cols, 0, 0)
                    fcntl.ioctl(master_fd, termios.TIOCSWINSZ, winsize)
                    continue
                except Exception:
                    pass
            os.write(master_fd, msg.encode("utf-8"))
    except WebSocketDisconnect:
        pass
    finally:
        reader_task.cancel()
        try:
            os.close(master_fd)
        except OSError:
            pass
        if proc.returncode is None:
            try:
                proc.send_signal(signal.SIGTERM)
            except ProcessLookupError:
                pass
        _ = loop
