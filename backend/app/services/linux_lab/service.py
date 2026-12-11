"""Module 3: Genuine Ubuntu Linux Laboratory container lifecycle, PTY sessions, and guided labs."""

from __future__ import annotations

import asyncio
import shlex
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status

from ...core.config import get_settings

LINUX_LAB_EXERCISES: list[dict[str, Any]] = [
    {
        "id": "net_diagnostics",
        "title": "TCP/IP, Routing & DNS Troubleshooting",
        "category": "networking",
        "difficulty": "beginner",
        "objectives": [
            "Inspect network interfaces (`ip addr`) and default route (`ip route`)",
            "Verify DNS resolver configuration (`/etc/resolv.conf`, `dig`)",
            "Create a diagnostic summary file at `/home/engineer/labs/net_report.txt`",
        ],
        "setup_cmd": "mkdir -p /home/engineer/labs",
        "verify_cmd": "test -s /home/engineer/labs/net_report.txt && ip route >/dev/null",
    },
    {
        "id": "file_permissions_users",
        "title": "Linux Users, Groups & File Permissions",
        "category": "administration",
        "difficulty": "beginner",
        "objectives": [
            "Create an operator script `/home/engineer/labs/collect.sh` with mode `0750`",
            "Create a read-only config `/home/engineer/labs/device.conf` with mode `0440`",
        ],
        "setup_cmd": "mkdir -p /home/engineer/labs",
        "verify_cmd": "test -x /home/engineer/labs/collect.sh && test -r /home/engineer/labs/device.conf",
    },
    {
        "id": "process_cron_admin",
        "title": "Process Monitoring, Logs & Cron Scheduling",
        "category": "operations",
        "difficulty": "intermediate",
        "objectives": [
            "Inspect running processes with `ps aux`",
            "Schedule a health check line in `/home/engineer/labs/health_cron.txt`",
        ],
        "setup_cmd": "mkdir -p /home/engineer/labs",
        "verify_cmd": "test -s /home/engineer/labs/health_cron.txt",
    },
    {
        "id": "firewall_ssh_hardening",
        "title": "OT Host Firewall & SSH Hardening",
        "category": "security",
        "difficulty": "intermediate",
        "objectives": [
            "Review active listening sockets (`ss -tulnp` or `netstat -tuln`)",
            "Draft a hardened UFW/iptables policy in `/home/engineer/labs/firewall.rules`",
        ],
        "setup_cmd": "mkdir -p /home/engineer/labs",
        "verify_cmd": "grep -qiE '502|22|DENY|DROP' /home/engineer/labs/firewall.rules",
    },
    {
        "id": "modbus_python_ot_bridge",
        "title": "Execute Python Modbus Client Inside Linux Lab",
        "category": "industrial_ot",
        "difficulty": "advanced",
        "objectives": [
            "Write a Python script `/home/engineer/workspace/poll_factory.py` using `pymodbus`",
            "Run the script against the active project Virtual Factory Modbus TCP server",
        ],
        "setup_cmd": "mkdir -p /home/engineer/workspace",
        "verify_cmd": "python3 -c 'import pymodbus; print(pymodbus.__version__)' && test -f /home/engineer/workspace/poll_factory.py",
    },
]


def _run_docker(args: list[str], timeout: int = 20) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)


def ensure_linux_image_available() -> bool:
    settings = get_settings()
    r = _run_docker(["image", "inspect", settings.linux_lab_image], timeout=10)
    if r.returncode == 0:
        return True
    # Try ubuntu:24.04 directly as fallback base if custom image hasn't been built yet
    r2 = _run_docker(["image", "inspect", "ubuntu:24.04"], timeout=10)
    return r2.returncode == 0


def _resolve_image() -> str:
    settings = get_settings()
    r = _run_docker(["image", "inspect", settings.linux_lab_image], timeout=10)
    return settings.linux_lab_image if r.returncode == 0 else "ubuntu:24.04"


async def create_and_start_container(
    *,
    container_name: str,
    project_id: str,
    org_id: str,
    cpu_limit: str,
    memory_limit: str,
    workspace_mount_dir: str,
) -> tuple[str, str]:
    """Create and start a genuine isolated Linux container (no Docker socket mounted)."""
    settings = get_settings()
    if not settings.docker_enabled:
        raise HTTPException(status_code=503, detail="Docker execution is disabled")

    image = await asyncio.to_thread(_resolve_image)
    Path(workspace_mount_dir).mkdir(parents=True, exist_ok=True)

    # Remove stale container with same name if exists
    await asyncio.to_thread(_run_docker, ["rm", "-f", container_name])

    cmd = [
        "run",
        "-d",
        "--name",
        container_name,
        "--hostname",
        container_name[:32],
        "--label",
        f"forgeot.project_id={project_id}",
        "--label",
        f"forgeot.org_id={org_id}",
        "--security-opt=no-new-privileges:true",
        "--pids-limit",
        "128",
        "--memory",
        memory_limit,
        "--cpus",
        cpu_limit,
        "--add-host=host.docker.internal:host-gateway",
        image,
        "sleep",
        "infinity",
    ]
    res = await asyncio.to_thread(_run_docker, cmd, 30)
    if res.returncode != 0:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to start Linux Lab container: {res.stderr.strip()}",
        )
    cid = res.stdout.strip()
    return cid, "running"


async def lifecycle_container(container_name: str, action: str) -> str:
    if action == "start":
        res = await asyncio.to_thread(_run_docker, ["start", container_name])
        new_status = "running"
    elif action == "stop":
        res = await asyncio.to_thread(_run_docker, ["stop", "-t", "3", container_name])
        new_status = "stopped"
    elif action == "restart":
        res = await asyncio.to_thread(_run_docker, ["restart", "-t", "3", container_name])
        new_status = "running"
    elif action == "remove":
        res = await asyncio.to_thread(_run_docker, ["rm", "-f", container_name])
        new_status = "removed"
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported action: {action}")

    if res.returncode != 0 and action != "remove":
        raise HTTPException(status_code=500, detail=res.stderr.strip() or f"Container {action} failed")
    return new_status


async def snapshot_container(container_name: str, label: str) -> dict[str, Any]:
    clean_tag = "".join(c if c.isalnum() or c in "-_" else "-" for c in label.lower())[:40] or "snap"
    image_ref = f"forgeot-snap-{container_name[:18]}:{clean_tag}"
    res = await asyncio.to_thread(_run_docker, ["commit", container_name, image_ref], 30)
    if res.returncode != 0:
        raise HTTPException(status_code=500, detail=f"Snapshot failed: {res.stderr.strip()}")
    return {
        "tag": clean_tag,
        "image_ref": image_ref,
        "image_id": res.stdout.strip()[:24],
        "created_at": datetime.now(UTC).isoformat(),
    }


async def exec_in_linux_container(container_name: str, command: str, timeout: int = 20) -> dict[str, Any]:
    """Execute a genuine bash command inside the container and return stdout/stderr/exit_code."""
    res = await asyncio.to_thread(
        _run_docker,
        ["exec", container_name, "/bin/bash", "-lc", command],
        timeout,
    )
    return {
        "command": command,
        "exit_code": res.returncode,
        "stdout": res.stdout[:40000],
        "stderr": res.stderr[:20000],
    }


async def inspect_linux_system(container_name: str) -> dict[str, Any]:
    """Collect real OS stats (uname, processes, interfaces, disk, listening ports) from container."""
    probe = (
        "echo '===UNAME==='; uname -a; "
        "echo '===IP==='; ip -br addr 2>/dev/null || hostname -I; "
        "echo '===PS==='; ps -eo pid,user,comm,%cpu,%mem --sort=-%cpu | head -n 15; "
        "echo '===DF==='; df -h /; "
        "echo '===PORTS==='; ss -tuln 2>/dev/null || true"
    )
    res = await exec_in_linux_container(container_name, probe, timeout=10)
    return {"exit_code": res["exit_code"], "raw_telemetry": res["stdout"], "stderr": res["stderr"]}


async def run_lab_verification(container_name: str, lab_id: str) -> dict[str, Any]:
    lab = next((x for x in LINUX_LAB_EXERCISES if x["id"] == lab_id), None)
    if lab is None:
        raise HTTPException(status_code=404, detail="Linux lab exercise not found")
    await exec_in_linux_container(container_name, lab["setup_cmd"])
    check = await exec_in_linux_container(container_name, lab["verify_cmd"])
    return {
        "lab_id": lab_id,
        "passed": check["exit_code"] == 0,
        "exit_code": check["exit_code"],
        "stdout": check["stdout"],
        "stderr": check["stderr"],
    }
