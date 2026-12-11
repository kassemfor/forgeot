"""Security acceptance tests: tenant isolation, RBAC, path traversal, read-only OT defaults, and agent revocation."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_tenant_isolation_and_rbac_enforcement(client) -> None:
    # Org A Manager creates project
    r_a = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "orgA.sec@forgeot.local",
            "full_name": "Org A Admin",
            "password": "Sec!Password2026",
            "organization_name": "Alpha Secure Org",
            "role": "org_admin",
        },
    )
    assert r_a.status_code == 201
    tok_a = r_a.json()["access_token"]
    org_a = r_a.json()["organization"]["id"]

    p_a = await client.post(
        "/api/v1/projects",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"org_id": org_a, "name": "Classified OT Project"},
    )
    assert p_a.status_code == 201
    proj_a_id = p_a.json()["id"]

    # Org B User MUST NOT read or mutate Org A's project
    r_b = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "orgB.sec@forgeot.local",
            "full_name": "Org B User",
            "password": "Sec!Password2026",
            "organization_name": "Beta Rival Org",
            "role": "org_admin",
        },
    )
    tok_b = r_b.json()["access_token"]
    cross_get = await client.get(
        f"/api/v1/projects/{proj_a_id}",
        headers={"Authorization": f"Bearer {tok_b}"},
    )
    assert cross_get.status_code == 403

    # Self-registration cannot escalate to platform_admin
    esc = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "hacker@forgeot.local",
            "full_name": "Escalator",
            "password": "Sec!Password2026",
            "role": "platform_admin",
        },
    )
    assert esc.status_code == 201
    assert esc.json()["user"]["is_platform_admin"] is False

    # Session revocation works after logout
    out = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {tok_b}"})
    assert out.status_code == 200
    after_out = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_b}"})
    assert after_out.status_code == 401


@pytest.mark.asyncio
async def test_workspace_path_traversal_and_ot_write_safety(client) -> None:
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "ot.safety@forgeot.local",
            "full_name": "OT Safety Lead",
            "password": "Sec!Password2026",
            "organization_name": "OT Safety Corp",
            "role": "ot_engineer",
        },
    )
    tok = r.json()["access_token"]
    org_id = r.json()["organization"]["id"]
    hdr = {"Authorization": f"Bearer {tok}"}

    proj = (await client.post("/api/v1/projects", headers=hdr, json={"org_id": org_id, "name": "Safety Test"})).json()
    ws = (
        await client.post(
            f"/api/v1/projects/{proj['id']}/python-workspaces",
            headers=hdr,
            json={"name": "ws-sec"},
        )
    ).json()

    # Path traversal blocked
    trav = await client.get(
        f"/api/v1/python-workspaces/{ws['id']}/file?path=../../../../etc/passwd",
        headers=hdr,
    )
    assert trav.status_code == 400

    # Physical device defaults to read-only and blocks writes until authorized + allowlisted + human-approved
    ag = (
        await client.post(
            f"/api/v1/projects/{proj['id']}/edge-agents",
            headers=hdr,
            json={"name": "edge-sec-01"},
        )
    ).json()
    dev = (
        await client.post(
            f"/api/v1/projects/{proj['id']}/devices",
            headers=hdr,
            json={
                "name": "Physical Boiler Valve",
                "source_mode": "physical_edge",
                "edge_agent_id": ag["id"],
                "write_allowlist": [10],
                "operating_limits": {"min": 0, "max": 100},
            },
        )
    ).json()

    # Default read-only rejects write
    blocked_ro = await client.post(
        f"/api/v1/devices/{dev['id']}/adapter/write",
        headers=hdr,
        json={"register_type": "holding_register", "address": 10, "value": 50},
    )
    assert blocked_ro.status_code == 403

    # Authorize physical write on allowlist [10]
    await client.patch(
        f"/api/v1/devices/{dev['id']}/safety",
        headers=hdr,
        json={"allow_physical_write": True, "write_allowlist": [10], "operating_limits": {"min": 0, "max": 100}},
    )

    # Non-allowlisted address still blocked
    blocked_addr = await client.post(
        f"/api/v1/devices/{dev['id']}/adapter/write",
        headers=hdr,
        json={"register_type": "holding_register", "address": 99, "value": 50},
    )
    assert blocked_addr.status_code == 403

    # Exceeding safe limit blocked
    blocked_lim = await client.post(
        f"/api/v1/devices/{dev['id']}/adapter/write",
        headers=hdr,
        json={"register_type": "holding_register", "address": 10, "value": 999},
    )
    assert blocked_lim.status_code == 400

    # Valid write enters human approval queue (NOT dispatched immediately!)
    pending_w = await client.post(
        f"/api/v1/devices/{dev['id']}/adapter/write",
        headers=hdr,
        json={"register_type": "holding_register", "address": 10, "value": 45},
    )
    assert pending_w.status_code == 200
    assert pending_w.json()["approval_required"] is True

    # Emergency revoke locks edge agent & devices
    rev = await client.post(f"/api/v1/edge-agents/{ag['id']}/revoke", headers=hdr)
    assert rev.status_code == 200
    assert rev.json()["status"] == "revoked"


@pytest.mark.asyncio
async def test_rate_limiting_enforcement() -> None:
    from fastapi import HTTPException
    from app.core.rate_limit import RateLimiter

    rl = RateLimiter()
    await rl.check("sec-test-ip", limit=3, window_sec=60)
    await rl.check("sec-test-ip", limit=3, window_sec=60)
    await rl.check("sec-test-ip", limit=3, window_sec=60)
    with pytest.raises(HTTPException) as exc:
        await rl.check("sec-test-ip", limit=3, window_sec=60)
    assert exc.value.status_code == 429
