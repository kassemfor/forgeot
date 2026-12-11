"""Module 11: Multi-Provider Project-Aware AI Engineering Assistant with Secret Redaction & Safety Gates."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.security import decrypt_secret, redact_secrets
from ...db.models import (
    AIProviderConfig,
    ArchitectureComponent,
    Device,
    NetworkTopology,
    Requirement,
    TelemetryPoint,
    TestRunRecord,
)


async def build_project_context(db: AsyncSession, project_id: str) -> dict[str, Any]:
    """Retrieve live permission-scoped project metadata for RAG context injection."""
    reqs = (await db.execute(select(Requirement).where(Requirement.project_id == project_id).limit(15))).scalars().all()
    devs = (await db.execute(select(Device).where(Device.project_id == project_id).limit(15))).scalars().all()
    comps = (await db.execute(select(ArchitectureComponent).where(ArchitectureComponent.project_id == project_id).limit(15))).scalars().all()
    nets = (await db.execute(select(NetworkTopology).where(NetworkTopology.project_id == project_id).limit(5))).scalars().all()
    telem = (
        await db.execute(
            select(TelemetryPoint).where(TelemetryPoint.project_id == project_id).order_by(TelemetryPoint.recorded_at.desc()).limit(25)
        )
    ).scalars().all()
    tests = (
        await db.execute(
            select(TestRunRecord).where(TestRunRecord.project_id == project_id).order_by(TestRunRecord.created_at.desc()).limit(10)
        )
    ).scalars().all()

    return {
        "requirements": [{"code": r.code, "title": r.title, "status": r.status} for r in reqs],
        "devices": [
            {
                "name": d.name,
                "protocol": d.protocol,
                "source_mode": d.source_mode,
                "host": d.host,
                "port": d.port,
                "serial_port": d.serial_port,
                "unit_id": d.unit_id,
                "status": d.status,
                "registers": d.register_map_json[:8],
            }
            for d in devs
        ],
        "components": [{"code": c.code, "name": c.name, "tech": c.technology} for c in comps],
        "networks": [{"name": n.name, "nodes": len(n.nodes_json), "validation": n.validation_report_json} for n in nets],
        "recent_telemetry": [
            {"metric": t.metric_name, "value": t.value, "is_simulated": t.is_simulated}
            for t in telem[:12]
        ],
        "recent_tests": [{"suite": tr.suite_name, "status": tr.status, "passed": tr.passed_tests, "failed": tr.failed_tests} for tr in tests],
    }


def _decode_modbus_hex_snippet(prompt: str) -> str | None:
    hex_match = re.search(r"\b(?:[0-9a-fA-F]{2}[\s:-]?){6,}\b", prompt)
    if not hex_match:
        return None
    clean = re.sub(r"[^0-9a-fA-F]", "", hex_match.group(0))
    if len(clean) < 12 or len(clean) % 2 != 0:
        return None
    raw = bytes.fromhex(clean)
    if len(raw) >= 8 and raw[2:4] == b"\x00\x00":  # Likely Modbus TCP MBAP
        tx_id = int.from_bytes(raw[0:2], "big")
        unit_id = raw[6]
        fc = raw[7]
        addr = int.from_bytes(raw[8:10], "big") if len(raw) >= 10 else 0
        return (
            f"### Modbus TCP ADU Decode\n"
            f"- **Transaction ID**: `0x{tx_id:04X}`\n"
            f"- **Unit ID**: `{unit_id}`\n"
            f"- **Function Code**: `0x{fc:02X}`\n"
            f"- **Start Address (0-based)**: `{addr}` (Doc Ref: `{40001 + addr if fc in (3, 6, 16) else addr}`)"
        )
    if len(raw) >= 4:
        unit_id = raw[0]
        fc = raw[1]
        return (
            f"### Modbus RTU ADU Decode\n"
            f"- **Slave ID**: `{unit_id}`\n"
            f"- **Function Code**: `0x{fc:02X}`\n"
            f"- **Payload Bytes**: `{raw[2:-2].hex(' ')}`\n"
            f"- **CRC-16 Bytes**: `{raw[-2:].hex(' ')}`"
        )
    return None


def _local_deterministic_response(task_kind: str, prompt: str, ctx: dict[str, Any]) -> str:
    """Offline engineering knowledge engine for air-gapped or zero-API-key deployments."""
    low = prompt.lower()
    devs = ctx.get("devices", [])
    primary = devs[0] if devs else {"name": "PLC-WT-01", "host": "127.0.0.1", "port": 15100, "unit_id": 1}

    hex_analysis = _decode_modbus_hex_snippet(prompt)
    if hex_analysis:
        return hex_analysis

    if task_kind == "modbus_code" or ("modbus" in low and ("code" in low or "python" in low or "client" in low)):
        return f"""### Generated PyModbus 3.16 Client for `{primary['name']}` (`{primary.get('source_mode', 'simulated')}`)

```python
import asyncio
from pymodbus.client import AsyncModbusTcpClient

async def read_device():
    client = AsyncModbusTcpClient("{primary['host']}", port={primary['port']}, timeout=2.5)
    await client.connect()
    try:
        resp = await client.read_input_registers(0, count=4, device_id={primary['unit_id']})
        if resp.isError():
            raise RuntimeError(f"Modbus exception: {{resp}}")
        print("Registers:", resp.registers)
    finally:
        client.close()

asyncio.run(read_device())
```

> **Safety Note**: Target `{primary['name']}` is `{primary.get('source_mode', 'simulated')}`. Physical equipment writes require explicit operator approval via Device Inventory."""

    if task_kind == "register_map" or "register map" in low:
        return """### Recommended Modbus Register Map (0-Based Protocol / 1-Based Doc Ref)

| Tag | Type | Protocol Addr | Doc Ref | DataType | Scale | Unit | Access |
|---|---|---|---|---|---|---|---|
| `pump_cmd` | Coil | `0` | `00001` | `BOOL` | `1` | `bool` | R/W |
| `speed_sp` | Holding Reg | `0` | `40001` | `UINT16` | `0.1` | `%` | R/W |
| `tank_level` | Input Reg | `0` | `30001` | `UINT16` | `0.1` | `%` | R/O |
| `pressure` | Input Reg | `2` | `30003` | `UINT16` | `0.01` | `bar` | R/O |"""

    if task_kind == "code_review" or "review" in low:
        return """### Automated Engineering Code Review Checklist
1. **Protocol Compatibility**: Verify `pymodbus>=3.10` keyword argument `device_id=` is used instead of legacy `unit=`/`slave=`.
2. **Resource Cleanup**: Ensure `client.close()` is wrapped in `try/finally` and connection timeouts are bounded (`<= 3.0s`).
3. **OT Safety**: Never execute unvalidated writes directly from untrusted user input without range clamping and allowlist checks.
4. **Tests**: Add unit assertions for scaling factors and exception paths (`resp.isError()`)."""

    if task_kind == "linux_troubleshoot" or "linux" in low or "bash" in low:
        return """### Linux OT Node Diagnostic Runbook
```bash
# 1. Inspect interfaces & routes
ip -br addr && ip route
# 2. Verify active Modbus TCP listeners / sockets
ss -tulnp | grep -E '502|15100'
# 3. Check process health and recent system logs
ps aux --sort=-%cpu | head -n 10
```"""

    if task_kind == "telemetry_analysis" or "telemetry" in low or "anomaly" in low:
        pts = ctx.get("recent_telemetry", [])
        summary = ", ".join(f"{p['metric']}={p['value']} ({'SIM' if p['is_simulated'] else 'HW'})" for p in pts[:6]) or "No telemetry points yet"
        return f"""### Project Telemetry & Health Analysis
- **Latest Observed Signals**: {summary}
- **Active Devices**: {len(devs)} configured ({sum(1 for d in devs if d.get('status') == 'faulted')} faulted)
- **Diagnostic Guidance**: Compare pump/motor current spikes against pressure/flow drops to distinguish mechanical cavitation from Modbus communication timeouts."""

    return (
        f"### ForgeOT Assistant Project Summary\n"
        f"- **Requirements Tracked**: {len(ctx.get('requirements', []))}\n"
        f"- **Architecture Components**: {len(ctx.get('components', []))}\n"
        f"- **Industrial Devices**: {len(devs)}\n"
        f"- **Recent Telemetry Points**: {len(ctx.get('recent_telemetry', []))}\n\n"
        f"**Guidance for your query**: `{redact_secrets(prompt[:200])}`\n"
        f"All simulated devices remain isolated from physical OT hardware; physical writes always require explicit operator approval."
    )


async def invoke_ai_assistant(
    db: AsyncSession,
    *,
    org_id: str,
    project_id: str | None,
    prompt: str,
    task_kind: str = "chat",
) -> dict[str, Any]:
    cfg = (await db.execute(select(AIProviderConfig).where(AIProviderConfig.org_id == org_id))).scalar_one_or_none()
    provider = cfg.provider if cfg else "local_deterministic"
    model_name = cfg.model_name if cfg else "forgeot-ot-engineer-v1"

    safe_prompt = redact_secrets(prompt)
    ctx = await build_project_context(db, project_id) if project_id else {}

    requires_human_approval = any(
        kw in safe_prompt.lower()
        for kw in ("write physical", "live plc", "modify production", "overwrite", "actuate physical")
    )

    system_prompt = (
        "You are ForgeOT AI Engineering Assistant. Clearly distinguish simulated vs physical devices. "
        "Never recommend bypassing safety interlocks or unapproved live hardware writes. "
        f"Project context: {json.dumps(ctx)[:3000]}"
    )

    response_text: str | None = None
    if provider == "openai" and cfg and cfg.encrypted_api_key:
        api_key = decrypt_secret(cfg.encrypted_api_key)
        if api_key:
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    r = await client.post(
                        cfg.endpoint_url or "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {api_key}"},
                        json={
                            "model": model_name or "gpt-4o-mini",
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": safe_prompt},
                            ],
                        },
                    )
                    if r.status_code < 400:
                        response_text = r.json()["choices"][0]["message"]["content"]
            except Exception:
                response_text = None

    elif provider == "anthropic" and cfg and cfg.encrypted_api_key:
        api_key = decrypt_secret(cfg.encrypted_api_key)
        if api_key:
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    r = await client.post(
                        cfg.endpoint_url or "https://api.anthropic.com/v1/messages",
                        headers={
                            "x-api-key": api_key,
                            "anthropic-version": "2023-06-01",
                            "content-type": "application/json",
                        },
                        json={
                            "model": model_name or "claude-3-5-sonnet-latest",
                            "max_tokens": 1200,
                            "system": system_prompt,
                            "messages": [{"role": "user", "content": safe_prompt}],
                        },
                    )
                    if r.status_code < 400:
                        response_text = r.json()["content"][0]["text"]
            except Exception:
                response_text = None

    elif provider == "ollama" and cfg and cfg.endpoint_url:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(
                    f"{cfg.endpoint_url.rstrip('/')}/api/generate",
                    json={"model": model_name or "llama3.1", "prompt": f"{system_prompt}\n\n{safe_prompt}", "stream": False},
                )
                if r.status_code < 400:
                    response_text = r.json().get("response")
        except Exception:
            response_text = None

    if not response_text:
        response_text = _local_deterministic_response(task_kind, safe_prompt, ctx)
        used_provider = f"{provider} (local_fallback)" if provider != "local_deterministic" else "local_deterministic"
    else:
        used_provider = provider

    redacted_resp = redact_secrets(response_text)
    token_est = max(1, (len(safe_prompt) + len(redacted_resp)) // 4)
    return {
        "provider": used_provider,
        "model_name": model_name,
        "redacted_prompt": safe_prompt,
        "response": redacted_resp,
        "token_estimate": token_est,
        "requires_human_approval": requires_human_approval,
        "context_summary": {
            "requirements": len(ctx.get("requirements", [])),
            "devices": len(ctx.get("devices", [])),
            "components": len(ctx.get("components", [])),
        },
    }
