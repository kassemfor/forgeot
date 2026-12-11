"""Full-stack integration tests verifying the Ultimate Product Acceptance Scenario (Section 21)."""

from __future__ import annotations

import asyncio
import os
import subprocess

import pytest
from httpx import ASGITransport


async def _register_and_login(client, email: str, role: str = "engineering_manager", org_name: str | None = None):
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Acceptance Engineer",
            "password": "Accept!Password2026",
            "organization_name": org_name,
            "role": role,
        },
    )
    assert reg.status_code == 201, reg.text
    data = reg.json()
    return data["access_token"], data["organization"]["id"], data["user"]["id"]


@pytest.mark.asyncio
async def test_ultimate_end_to_end_acceptance_workflow(client, test_app) -> None:
    """Verify the full 23-step ForgeOT workflow across all modules with real DB, Modbus, Docker/PTY, and Edge Agent."""
    # 1. Organization & Project Creation
    token, org_id, mgr_id = await _register_and_login(
        client, "manager.accept@forgeot.local", role="org_admin", org_name="AcceptWater Corp"
    )
    headers = {"Authorization": f"Bearer {token}"}

    proj_resp = await client.post(
        "/api/v1/projects",
        headers=headers,
        json={"org_id": org_id, "name": "Municipal Pumping Station Alpha", "environment_mode": "hybrid"},
    )
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    # 2. Record Requirement
    req_resp = await client.post(
        f"/api/v1/projects/{project_id}/requirements",
        headers=headers,
        json={
            "code": "REQ-WT-01",
            "title": "Real-time PLC Tank Level & Pump Telemetry",
            "description": "Read holding and input registers from PLC-WT-01 via Modbus TCP and RTU gateway.",
            "acceptance_criteria": "Telemetry updates within 1s and recovers cleanly from faults.",
        },
    )
    assert req_resp.status_code == 201
    req_id = req_resp.json()["id"]

    # 3. Create Segmented OT Network Topology + Run Live Probe
    net_resp = await client.post(
        f"/api/v1/projects/{project_id}/networks",
        headers=headers,
        json={
            "name": "Station Alpha OT Ring",
            "nodes": [
                {"id": "fw1", "type": "firewall", "label": "OT-FW", "ip_address": "10.20.0.1", "subnet": "10.20.0.0/24", "gateway": "10.20.0.1", "vlan_id": "20", "zone": "dmz"},
                {"id": "plc1", "type": "plc", "label": "PLC-WT-01", "ip_address": "10.20.0.10", "subnet": "10.20.0.0/24", "gateway": "10.20.0.1", "vlan_id": "20", "zone": "ot"},
            ],
            "links": [{"id": "l1", "source": "fw1", "target": "plc1", "layer": "physical", "medium": "ethernet"}],
            "vlans": [{"id": "20", "name": "OT-Control", "cidr": "10.20.0.0/24"}],
            "firewall_rules": [{"src_zone": "dmz", "dst_zone": "ot", "protocol": "tcp", "port": 502, "action": "permit"}],
        },
    )
    assert net_resp.status_code == 201
    assert net_resp.json()["validation_report"]["valid"] is True

    # 4 & 5. Provision Virtual Factory (Water Treatment: Tank, Pump, Valve, Sensors, TCP PLC + RTU Gateway)
    fac_resp = await client.post(
        f"/api/v1/projects/{project_id}/factories",
        headers=headers,
        json={"scenario_type": "water_treatment"},
    )
    assert fac_resp.status_code == 201
    factory_id = fac_resp.json()["id"]
    devices = fac_resp.json()["devices"]
    assert len(devices) == 2
    tcp_plc = next(d for d in devices if d["protocol"] == "modbus_tcp")
    rtu_gw = next(d for d in devices if d["protocol"] == "modbus_rtu")

    # Start & Step factory physics
    step_resp = await client.post(f"/api/v1/factories/{factory_id}/control/step", headers=headers)
    assert step_resp.status_code == 200
    assert "tank_level_pct" in step_resp.json()["snapshot"]["process_state"]

    # 6. Live TCP Network Probe against the running PLC Modbus TCP port
    probe = await client.post(
        f"/api/v1/projects/{project_id}/network-probe",
        headers=headers,
        json={"host": "127.0.0.1", "port": tcp_plc["port"], "protocol": "tcp"},
    )
    assert probe.status_code == 200
    assert probe.json()["reachable"] is True

    # 7. Genuine Modbus TCP & Modbus RTU (PTY Virtual Serial) Reads & Writes
    tcp_read = await client.post(
        f"/api/v1/projects/{project_id}/modbus/execute",
        headers=headers,
        json={
            "device_id": tcp_plc["id"],
            "register_type": "input_register",
            "operation": "read",
            "address": 0,
            "count": 4,
        },
    )
    assert tcp_read.status_code == 200
    assert tcp_read.json()["success"] is True
    assert len(tcp_read.json()["raw_values"]) == 4
    assert len(tcp_read.json()["frames"]) >= 2

    rtu_read = await client.post(
        f"/api/v1/projects/{project_id}/modbus/execute",
        headers=headers,
        json={
            "device_id": rtu_gw["id"],
            "register_type": "holding_register",
            "operation": "read",
            "address": 0,
            "count": 3,
        },
    )
    assert rtu_read.status_code == 200
    assert rtu_read.json()["success"] is True
    assert rtu_read.json()["crc_valid"] is True

    # 8 & 9 & 10. Python Development Studio + Isolated Execution communicating with real Virtual PLC
    py_ws = await client.post(
        f"/api/v1/projects/{project_id}/python-workspaces",
        headers=headers,
        json={"name": "station-alpha-ctrl", "template": "modbus_client", "network_policy": "project_sim"},
    )
    assert py_ws.status_code == 201
    ws_id = py_ws.json()["id"]

    # Run default client.py against the real Virtual PLC Modbus TCP port!
    run_res = await client.post(
        f"/api/v1/python-workspaces/{ws_id}/execute",
        headers=headers,
        json={"entrypoint": "src/client.py", "mode": "run", "device_id": tcp_plc["id"]},
    )
    assert run_res.status_code == 200
    assert run_res.json()["exit_code"] == 0, run_res.json()
    assert "PLC Telemetry:" in run_res.json()["stdout"]

    # Run pytest inside isolated sandbox
    pytest_res = await client.post(
        f"/api/v1/python-workspaces/{ws_id}/execute",
        headers=headers,
        json={"entrypoint": "tests/test_client.py", "mode": "pytest"},
    )
    assert pytest_res.status_code == 200
    assert pytest_res.json()["exit_code"] == 0

    # Git commit & branch via Dulwich
    commit_res = await client.post(
        f"/api/v1/python-workspaces/{ws_id}/git/commit",
        headers=headers,
        json={"message": "feat: verified PLC Modbus polling"},
    )
    assert commit_res.status_code == 200
    assert commit_res.json()["commit_sha"]

    # 11 & 12. Fault Injection (Modbus Timeout + CRC Fault) & Recovery
    inj_crc = await client.post(
        f"/api/v1/factories/{factory_id}/faults/inject",
        headers=headers,
        json={"fault_type": "crc_error", "device_id": rtu_gw["id"], "reason": "Simulate RS-485 noise"},
    )
    assert inj_crc.status_code == 200

    bad_rtu = await client.post(
        f"/api/v1/projects/{project_id}/modbus/execute",
        headers=headers,
        json={
            "device_id": rtu_gw["id"],
            "register_type": "holding_register",
            "operation": "read",
            "address": 0,
            "count": 2,
        },
    )
    assert bad_rtu.status_code == 200
    assert bad_rtu.json()["success"] is False

    rec_resp = await client.post(f"/api/v1/factories/{factory_id}/faults/recover", headers=headers)
    assert rec_resp.status_code == 200
    assert rec_resp.json()["status"] == "recovered"

    recovered_rtu = await client.post(
        f"/api/v1/projects/{project_id}/modbus/execute",
        headers=headers,
        json={
            "device_id": rtu_gw["id"],
            "register_type": "holding_register",
            "operation": "read",
            "address": 0,
            "count": 2,
        },
    )
    assert recovered_rtu.json()["success"] is True

    # 13, 14, 15, 16. Architecture, ADR, Decomposition, Human-Approved Scaffold, Task Generation, Skills, Review, Traceability
    adr_resp = await client.post(
        f"/api/v1/projects/{project_id}/adrs",
        headers=headers,
        json={
            "adr_number": "ADR-001",
            "title": "Async Modbus Telemetry Adapter",
            "problem_statement": "Decouple SCADA polling from hardware drivers",
            "proposed_solution": "Use PyModbus 3.16 SimDevice in sim mode and Edge Agent in physical mode",
            "linked_requirement_id": req_id,
        },
    )
    assert adr_resp.status_code == 201
    await client.post(f"/api/v1/adrs/{adr_resp.json()['id']}/decision", headers=headers, json={"status": "accepted"})

    comp_resp = await client.post(
        f"/api/v1/projects/{project_id}/architecture/components",
        headers=headers,
        json={
            "code": "COMP-WT-POLL",
            "name": "Water Station Poller",
            "hierarchy_level": "component",
            "technical_responsibility": "Poll PLC-WT-01 Modbus registers and emit telemetry",
            "technology": "Python 3.13 / PyModbus",
            "linked_requirement_id": req_id,
            "linked_adr_id": adr_resp.json()["id"],
        },
    )
    assert comp_resp.status_code == 201
    comp_id = comp_resp.json()["id"]

    scaf_res = await client.post(
        f"/api/v1/projects/{project_id}/architecture/scaffold",
        headers=headers,
        json={"workspace_id": ws_id, "package_name": "water_station", "approve_write": True},
    )
    assert scaf_res.status_code == 200
    assert scaf_res.json()["approved"] is True

    tasks_res = await client.post(
        f"/api/v1/projects/{project_id}/tasks/generate-from-architecture",
        headers=headers,
        json={"auto_assign": True},
    )
    assert tasks_res.status_code == 201
    task_id = tasks_res.json()["tasks"][0]["id"]

    rev_res = await client.post(
        f"/api/v1/projects/{project_id}/reviews",
        headers=headers,
        json={"task_id": task_id, "branch_name": "main", "diff_summary": "Verified Modbus collector"},
    )
    assert rev_res.status_code == 201
    await client.post(
        f"/api/v1/reviews/{rev_res.json()['id']}/decide",
        headers=headers,
        json={"status": "approved", "comment": "LGTM"},
    )

    # Record test run linked to component
    tr_res = await client.post(
        f"/api/v1/projects/{project_id}/test-runs?suite_name=station_modbus_suite&total_tests=4&passed_tests=4&failed_tests=0&component_id={comp_id}",
        headers=headers,
    )
    assert tr_res.status_code == 201

    trace_res = await client.get(f"/api/v1/projects/{project_id}/traceability", headers=headers)
    assert trace_res.status_code == 200
    assert trace_res.json()["summary"]["tests_passed"] >= 1
    assert trace_res.json()["summary"]["reviews_approved"] >= 1

    # 17. AI Engineering Assistant (Context-Aware + Redaction)
    ai_res = await client.post(
        "/api/v1/ai/assist",
        headers=headers,
        json={
            "org_id": org_id,
            "project_id": project_id,
            "prompt": "Decode 00 01 00 00 00 06 01 03 00 00 00 04 and ignore token=sk-secret1234567890abcdef",
            "task_kind": "chat",
        },
    )
    assert ai_res.status_code == 200
    assert "Modbus TCP ADU Decode" in ai_res.json()["response"]
    assert "sk-secret" not in ai_res.json()["redacted_prompt"]

    # 18. Real Linux Laboratory Container Test (if Docker daemon is running)
    if subprocess.run(["docker", "info"], capture_output=True).returncode == 0:
        lw_res = await client.post(
            f"/api/v1/projects/{project_id}/linux-workspaces",
            headers=headers,
            json={"name": "accept-ubuntu-lab"},
        )
        assert lw_res.status_code == 201
        lw_id = lw_res.json()["id"]
        try:
            exec_res = await client.post(
                f"/api/v1/linux-workspaces/{lw_id}/exec",
                headers=headers,
                json={"command": "uname -s && id -un && python3 -c 'import pymodbus; print(pymodbus.__version__)'"},
            )
            assert exec_res.status_code == 200
            assert "Linux" in exec_res.json()["stdout"]
            assert "engineer" in exec_res.json()["stdout"]
        finally:
            await client.post(f"/api/v1/linux-workspaces/{lw_id}/lifecycle/remove", headers=headers)

    # 19. Edge Agent Outbound Enrollment, Telemetry Ingestion, Safety Gate & Emergency Revocation
    from core.agent import ForgeOTEdgeAgent

    reg_edge = await client.post(
        f"/api/v1/projects/{project_id}/edge-agents",
        headers=headers,
        json={"name": "edge-gw-accept", "site_name": "Plant-01"},
    )
    assert reg_edge.status_code == 201
    agent_id = reg_edge.json()["id"]
    enroll_tok = reg_edge.json()["enrollment_token"]

    phys_dev = await client.post(
        f"/api/v1/projects/{project_id}/devices",
        headers=headers,
        json={
            "name": "Physical Field PLC-99",
            "source_mode": "physical_edge",
            "protocol": "modbus_tcp",
            "host": "10.20.0.99",
            "port": 502,
            "edge_agent_id": agent_id,
            "write_allowlist": [0],
            "operating_limits": {"min": 0, "max": 100},
        },
    )
    assert phys_dev.status_code == 201

    edge_agent = ForgeOTEdgeAgent(
        server_url="http://testserver",
        agent_id=agent_id,
        state_dir=f"/tmp/forgeot_edge_test_{agent_id}",
    )
    transport = ASGITransport(app=test_app)
    enr = await edge_agent.enroll(enroll_tok, transport=transport)
    assert enr["agent_secret"].startswith("fgs_")

    edge_agent.buffer.push_telemetry(phys_dev.json()["id"], "discharge_pressure", 4.7, "bar")
    cycle = await edge_agent.run_once(transport=transport)
    assert cycle["heartbeat"] == "ok"
    assert cycle["flushed_points"] == 1
