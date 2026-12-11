"""Performance & concurrency benchmark tests for ForgeOT Modbus, Virtual Factory, and API."""

from __future__ import annotations

import asyncio
import time

import pytest


@pytest.mark.asyncio
async def test_concurrent_modbus_and_factory_throughput(client) -> None:
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "perf.lead@forgeot.local",
            "full_name": "Perf Lead",
            "password": "Perf!Password2026",
            "organization_name": "Perf Org",
            "role": "org_admin",
        },
    )
    tok = r.json()["access_token"]
    org_id = r.json()["organization"]["id"]
    hdr = {"Authorization": f"Bearer {tok}"}

    proj = (await client.post("/api/v1/projects", headers=hdr, json={"org_id": org_id, "name": "Perf Plant"})).json()
    fac = (
        await client.post(
            f"/api/v1/projects/{proj['id']}/factories",
            headers=hdr,
            json={"scenario_type": "thermal_tank_flow"},
        )
    ).json()
    dev = fac["devices"][0]

    # Benchmark 30 concurrent Modbus TCP reads directly against the running SimDevice
    from app.services.protocol_engine.service import modbus_runtime

    t0 = time.perf_counter()
    results = await asyncio.gather(
        *[
            modbus_runtime.execute_client_operation(
                protocol="tcp",
                host=dev["host"],
                port=dev["port"],
                unit_id=dev["unit_id"],
                register_type="input_register",
                operation="read",
                address=0,
                count=3,
            )
            for _ in range(30)
        ]
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert all(res["success"] for res in results)
    assert elapsed_ms < 5000.0, f"30 concurrent Modbus reads took {elapsed_ms:.1f}ms"
    print(f"[PERF] 30 concurrent Modbus TCP reads completed in {elapsed_ms:.1f} ms")
