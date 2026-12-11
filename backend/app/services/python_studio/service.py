"""Module 2: Python Development Studio service (files, templates, Dulwich Git, isolated sandbox execution)."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from dulwich import porcelain
from dulwich.repo import Repo
from fastapi import HTTPException, status

from ...core.config import get_settings

PYTHON_TEMPLATES: dict[str, dict[str, str]] = {
    "modbus_client": {
        "README.md": "# Industrial Modbus TCP Client\n\nConnects to the project's simulated or edge Modbus TCP device using `pymodbus>=3.16`.\n",
        "requirements.txt": "pymodbus>=3.16.3\npytest>=8.3.0\n",
        "src/client.py": '''"""Production-style Modbus TCP telemetry client for ForgeOT."""

import asyncio
import os
from pymodbus.client import AsyncModbusTcpClient


async def poll_plc(host: str | None = None, port: int | None = None, device_id: int = 1) -> dict:
    target_host = host or os.environ.get("FORGEOT_MODBUS_HOST", "127.0.0.1")
    target_port = int(port or os.environ.get("FORGEOT_MODBUS_PORT", "15100"))
    client = AsyncModbusTcpClient(target_host, port=target_port, timeout=3.0)
    await client.connect()
    try:
        hr = await client.read_holding_registers(0, count=6, device_id=device_id)
        co = await client.read_coils(0, count=4, device_id=device_id)
        if hr.isError():
            raise RuntimeError(f"Modbus read error: {hr}")
        return {
            "host": target_host,
            "port": target_port,
            "device_id": device_id,
            "holding_registers": list(hr.registers),
            "coils": list(co.bits[:4]) if not co.isError() else [],
        }
    finally:
        client.close()


if __name__ == "__main__":
    result = asyncio.run(poll_plc())
    print("PLC Telemetry:", result)
''',
        "tests/test_client.py": '''"""Unit tests for Modbus client formatting."""

def scale_register(raw_value: int, scale: float = 0.1) -> float:
    return round(raw_value * scale, 2)


def test_scale_register() -> None:
    assert scale_register(425, 0.1) == 42.5
    assert scale_register(0, 0.1) == 0.0
''',
    },
    "modbus_rtu_poller": {
        "README.md": "# Modbus RTU / RS-485 Poller\n\nCommunicates with virtual or Edge RS-485 serial devices.\n",
        "requirements.txt": "pymodbus>=3.16.3\npyserial>=3.5\n",
        "src/rtu_poller.py": '''"""Modbus RTU serial poller."""

import asyncio
import os
from pymodbus.client import AsyncModbusSerialClient


async def read_rtu(port: str | None = None, baudrate: int = 9600, device_id: int = 1) -> list[int]:
    serial_port = port or os.environ.get("FORGEOT_SERIAL_PORT", "/dev/ttyS0")
    client = AsyncModbusSerialClient(port=serial_port, baudrate=baudrate, bytesize=8, parity="N", stopbits=1, timeout=2.0)
    await client.connect()
    try:
        res = await client.read_holding_registers(0, count=4, device_id=device_id)
        if res.isError():
            raise RuntimeError(f"RTU error: {res}")
        return list(res.registers)
    finally:
        client.close()


if __name__ == "__main__":
    print("RTU Registers:", asyncio.run(read_rtu()))
''',
        "tests/test_rtu.py": '''def test_crc16_modbus() -> None:
    # Verify standard Modbus CRC-16 for frame 01 03 00 00 00 03 -> 0xCB05 (wire: 05 CB)
    frame = bytes.fromhex("010300000003")
    crc = 0xFFFF
    for b in frame:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if (crc & 1) else (crc >> 1)
    assert crc.to_bytes(2, "little").hex() == "05cb"
''',
    },
    "fastapi_telemetry_api": {
        "README.md": "# Industrial Telemetry Micro-API\n\nFastAPI health & device telemetry endpoint template.\n",
        "requirements.txt": "fastapi>=0.115.0\npydantic>=2.10.0\n",
        "src/app.py": '''from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="OT Telemetry Service")


class Reading(BaseModel):
    tag: str
    value: float
    unit: str


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/readings")
def ingest(reading: Reading) -> dict:
    return {"accepted": True, "tag": reading.tag, "value": reading.value}


if __name__ == "__main__":
    print("Telemetry API initialized:", [r.path for r in app.routes])
''',
        "tests/test_api.py": '''from src.app import ingest, Reading


def test_ingest() -> None:
    res = ingest(Reading(tag="TT-101", value=64.2, unit="C"))
    assert res["accepted"] is True
    assert res["tag"] == "TT-101"
''',
    },
}


def safe_workspace_path(workspace_root: str, relative_path: str) -> Path:
    """Resolve a path strictly inside workspace_root, rejecting path traversal."""
    root = Path(workspace_root).resolve()
    clean = relative_path.lstrip("/\\")
    target = (root / clean).resolve()
    if not target.is_relative_to(root):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Path escapes workspace root")
    return target


def initialize_workspace_disk(workspace_path: str, template: str) -> None:
    root = Path(workspace_path)
    root.mkdir(parents=True, exist_ok=True)
    files = PYTHON_TEMPLATES.get(template, PYTHON_TEMPLATES["modbus_client"])
    for rel, content in files.items():
        fp = safe_workspace_path(workspace_path, rel)
        fp.parent.mkdir(parents=True, exist_ok=True)
        if not fp.exists():
            fp.write_text(content, encoding="utf-8")

    if not (root / ".git").exists():
        repo = Repo.init(str(root))
        cfg = repo.get_config()
        cfg.set((b"user",), b"name", b"ForgeOT Engineer")
        cfg.set((b"user",), b"email", b"engineer@forgeot.local")
        cfg.write_to_path()
        porcelain.add(str(root), paths=[str(root / rel) for rel in files])
        porcelain.commit(str(root), message=b"chore: initialize workspace template", author=b"ForgeOT <engineer@forgeot.local>", committer=b"ForgeOT <engineer@forgeot.local>")


def list_workspace_files(workspace_path: str) -> list[dict[str, Any]]:
    root = Path(workspace_path).resolve()
    if not root.exists():
        return []
    out: list[dict[str, Any]] = []
    for item in sorted(root.rglob("*")):
        if ".git" in item.parts or ".venv" in item.parts or "__pycache__" in item.parts:
            continue
        rel = item.relative_to(root).as_posix()
        out.append(
            {
                "path": rel,
                "is_dir": item.is_dir(),
                "size": 0 if item.is_dir() else item.stat().st_size,
            }
        )
    return out


def read_workspace_file(workspace_path: str, relative_path: str) -> str:
    target = safe_workspace_path(workspace_path, relative_path)
    if not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
    return target.read_text(encoding="utf-8")


def write_workspace_file(workspace_path: str, relative_path: str, content: str) -> None:
    target = safe_workspace_path(workspace_path, relative_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def delete_workspace_file(workspace_path: str, relative_path: str) -> None:
    target = safe_workspace_path(workspace_path, relative_path)
    if target.is_dir():
        shutil.rmtree(target)
    elif target.exists():
        target.unlink()


def git_status_and_log(workspace_path: str) -> dict[str, Any]:
    root = Path(workspace_path)
    if not (root / ".git").exists():
        return {"branch": "main", "branches": [], "commits": [], "staged": [], "unstaged": []}
    repo = Repo(str(root))
    try:
        active_ref = repo.refs.read_ref(b"HEAD") or b"refs/heads/main"
        branch = active_ref.decode().split("/")[-1]
    except Exception:
        branch = "main"

    branches = [
        ref.decode().replace("refs/heads/", "")
        for ref in repo.refs.keys()
        if ref.startswith(b"refs/heads/")
    ]
    commits = []
    try:
        for entry in repo.get_walker(max_entries=15):
            c = entry.commit
            commits.append(
                {
                    "sha": c.id.decode()[:10],
                    "message": c.message.decode(errors="replace").strip(),
                    "author": c.author.decode(errors="replace"),
                    "timestamp": c.commit_time,
                }
            )
    except Exception:
        pass

    st = porcelain.status(str(root))
    unstaged = [p.decode() if isinstance(p, bytes) else str(p) for p in st.unstaged]
    untracked = [p for p in st.untracked if not p.startswith(".venv") and "__pycache__" not in p]
    staged = [
        p.decode() if isinstance(p, bytes) else str(p)
        for lst in st.staged.values()
        for p in lst
    ]
    return {
        "branch": branch,
        "branches": branches,
        "commits": commits,
        "staged": staged,
        "unstaged": unstaged + untracked,
    }


def git_commit_all(workspace_path: str, message: str, author_email: str) -> str:
    root = Path(workspace_path)
    repo = Repo(str(root))
    files = [
        str(p)
        for p in root.rglob("*")
        if p.is_file() and ".git" not in p.parts and ".venv" not in p.parts and "__pycache__" not in p.parts
    ]
    if files:
        porcelain.add(str(root), paths=files)
    author = f"ForgeOT Engineer <{author_email}>".encode()
    sha = porcelain.commit(str(root), message=message.encode(), author=author, committer=author)
    return sha.decode()[:10]


def git_create_or_checkout_branch(workspace_path: str, branch_name: str) -> str:
    repo = Repo(workspace_path)
    ref_name = f"refs/heads/{branch_name}".encode()
    if ref_name not in repo.refs:
        head_sha = repo.head()
        repo.refs[ref_name] = head_sha
    repo.refs.set_symbolic_ref(b"HEAD", ref_name)
    return branch_name


def _docker_image_exists(image: str) -> bool:
    if not shutil.which("docker"):
        return False
    r = subprocess.run(["docker", "image", "inspect", image], capture_output=True, text=True)
    return r.returncode == 0


async def execute_in_sandbox(
    *,
    workspace_path: str,
    entrypoint: str = "src/client.py",
    mode: str = "run",  # run | pytest | debug_trace | pip_install
    packages: list[str] | None = None,
    env_vars: dict[str, str] | None = None,
    cpu_limit: str = "0.5",
    memory_limit: str = "256m",
    timeout_sec: int = 30,
    network_policy: str = "project_sim",
) -> dict[str, Any]:
    """Execute Python code or pytest inside an isolated non-root container with strict quotas."""
    settings = get_settings()
    safe_workspace_path(workspace_path, entrypoint if mode != "pip_install" else "requirements.txt")
    t0 = time.perf_counter()

    merged_env = {
        "PYTHONPATH": "/workspace",
        "PYTHONDONTWRITEBYTECODE": "1",
        **(env_vars or {}),
    }

    if mode == "run":
        py_cmd = ["python3", entrypoint]
    elif mode == "pytest":
        py_cmd = ["python3", "-m", "pytest", "-v", "--tb=short"]
    elif mode == "debug_trace":
        # Runs script under structured trace/local-frame inspection wrapper
        py_cmd = [
            "python3",
            "-c",
            (
                "import runpy, sys, traceback; "
                f"sys.argv = [{entrypoint!r}]; "
                "print('[DEBUG TRACE START]'); "
                "try:\n"
                f"  runpy.run_path({entrypoint!r}, run_name='__main__')\n"
                "except Exception:\n"
                "  traceback.print_exc()\n"
                "  sys.exit(1)\n"
                "print('[DEBUG TRACE COMPLETE]')"
            ),
        ]
    elif mode == "pip_install":
        if not packages:
            raise HTTPException(status_code=400, detail="No packages specified")
        # Strictly validate package specifiers to block shell injection
        for pkg in packages:
            if not all(c.isalnum() or c in "-_.=<>![]" for c in pkg):
                raise HTTPException(status_code=400, detail=f"Invalid package specifier: {pkg}")
        py_cmd = ["pip", "install", "--target", "/workspace/.pydeps", *packages]
        merged_env["PYTHONPATH"] = "/workspace:/workspace/.pydeps"
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported run mode: {mode}")

    if (Path(workspace_path) / ".pydeps").exists():
        merged_env["PYTHONPATH"] = "/workspace:/workspace/.pydeps"

    use_docker = settings.docker_enabled and _docker_image_exists(settings.python_sandbox_image)

    if use_docker:
        import secrets

        # On Docker Desktop (macOS) or Linux with --add-host, map host simulation ports cleanly
        if network_policy == "isolated":
            net_args = ["--network", "none"]
        else:
            net_args = ["--add-host=host.docker.internal:host-gateway"]
            if merged_env.get("FORGEOT_MODBUS_HOST") in (None, "127.0.0.1", "localhost"):
                # Inside Compose, backend listens on 0.0.0.0:port -> host.docker.internal reaches host-mapped ports
                merged_env["FORGEOT_MODBUS_HOST"] = "host.docker.internal"

        env_flags: list[str] = []
        for k, v in merged_env.items():
            env_flags.extend(["-e", f"{k}={v}"])

        cname = f"forgeot-py-{secrets.token_hex(5)}"
        create_cmd = [
            "docker",
            "create",
            "--name",
            cname,
            "--init",
            "--user",
            "10001:10001",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            "--pids-limit",
            str(settings.execution_pids_limit),
            "--memory",
            memory_limit,
            "--cpus",
            cpu_limit,
            *net_args,
            "-w",
            "/workspace",
            *env_flags,
            settings.python_sandbox_image,
            *py_cmd,
        ]
        isolation_mode = f"docker_sandbox ({settings.python_sandbox_image})"
    else:
        cname = ""
        create_cmd = []
        # Isolated workspace subprocess fallback with clean sanitized env (never inherits platform secrets)
        if mode == "pip_install":
            cmd = [sys.executable, "-m", "pip", "install", "--target", str(Path(workspace_path) / ".pydeps"), *(packages or [])]
        else:
            cmd = [sys.executable, *py_cmd[1:]] if py_cmd[0] == "python3" else py_cmd
        clean_env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(Path(workspace_path).resolve()),
            "PYTHONPATH": str(Path(workspace_path).resolve())
            + (f":{Path(workspace_path).resolve() / '.pydeps'}" if (Path(workspace_path) / ".pydeps").exists() else ""),
            "PYTHONDONTWRITEBYTECODE": "1",
            **{k: v for k, v in (env_vars or {}).items()},
        }
        merged_env = clean_env
        isolation_mode = "restricted_subprocess_fallback"

    def _run_sync():
        ws_abs = str(Path(workspace_path).resolve())
        if not use_docker:
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=ws_abs,
                    env=merged_env,
                    capture_output=True,
                    text=True,
                    timeout=timeout_sec,
                )
                return proc.returncode, proc.stdout, proc.stderr
            except subprocess.TimeoutExpired as exc:
                return 124, (exc.stdout or "") if isinstance(exc.stdout, str) else "", f"Execution timed out after {timeout_sec}s"

        try:
            cr = subprocess.run(create_cmd, capture_output=True, text=True, timeout=15)
            if cr.returncode != 0:
                return cr.returncode, cr.stdout, cr.stderr
            cp = subprocess.run(["docker", "cp", f"{ws_abs}/.", f"{cname}:/workspace"], capture_output=True, text=True, timeout=15)
            if cp.returncode != 0:
                return cp.returncode, cp.stdout, cp.stderr
            try:
                proc = subprocess.run(
                    ["docker", "start", "-a", cname],
                    capture_output=True,
                    text=True,
                    timeout=timeout_sec,
                )
                if mode == "pip_install" and proc.returncode == 0:
                    subprocess.run(
                        ["docker", "cp", f"{cname}:/workspace/.pydeps", ws_abs],
                        capture_output=True,
                        text=True,
                        timeout=15,
                    )
                return proc.returncode, proc.stdout, proc.stderr
            except subprocess.TimeoutExpired as exc:
                subprocess.run(["docker", "kill", cname], capture_output=True)
                return 124, (exc.stdout or "") if isinstance(exc.stdout, str) else "", f"Execution timed out after {timeout_sec}s"
        finally:
            subprocess.run(["docker", "rm", "-f", cname], capture_output=True)

    exit_code, stdout, stderr = await asyncio.to_thread(_run_sync)
    duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "exit_code": exit_code,
        "stdout": stdout[:50000],
        "stderr": stderr[:20000],
        "duration_ms": duration_ms,
        "isolation_mode": isolation_mode,
    }
