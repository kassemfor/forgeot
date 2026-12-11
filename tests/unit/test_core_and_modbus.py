"""Unit tests covering security, RBAC, Modbus encoding/decoding, CRC-16, network validation, and architecture scaffolding."""

from __future__ import annotations

import pytest

from app.core.rbac import Permission, Role, has_permission
from app.core.security import (
    EdgeCertificateAuthority,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    redact_secrets,
    sign_edge_payload,
    verify_edge_signature,
    verify_password,
)
from app.services.architecture_engine.service import preview_component_scaffold, synthesize_dsl_and_mermaid
from app.services.network_studio.service import export_containerlab_yaml, trace_path_and_firewall, validate_topology
from app.services.protocol_engine.service import (
    compute_modbus_crc16,
    decode_register_values,
    encode_register_value,
    export_register_map_csv,
    parse_register_map_csv,
    protocol_to_reference_address,
    reference_to_protocol_address,
    verify_modbus_rtu_crc,
)


def test_password_hashing_and_verification() -> None:
    pw = "StrongOT!Password#2026"
    h = hash_password(pw)
    assert h.startswith("pbkdf2_sha256$")
    assert verify_password(pw, h) is True
    assert verify_password("wrong", h) is False


def test_secret_encryption_and_redaction() -> None:
    secret = "ghp_ExampleSecretToken1234567890abcdef"
    enc = encrypt_secret(secret)
    assert enc != secret
    assert decrypt_secret(enc) == secret

    raw_log = f"Authorization: Bearer abcdef1234567890 token={secret} sk-proj-1234567890abcdef1234"
    redacted = redact_secrets(raw_log)
    assert secret not in redacted
    assert "sk-proj-" not in redacted
    assert "[REDACTED]" in redacted


def test_rbac_permission_matrix() -> None:
    assert has_permission(Role.JUNIOR_DEVELOPER.value, Permission.CODE_EXECUTE) is True
    assert has_permission(Role.JUNIOR_DEVELOPER.value, Permission.OT_PHYSICAL_WRITE) is False
    assert has_permission(Role.OT_ENGINEER.value, Permission.OT_PHYSICAL_WRITE) is True
    assert has_permission(Role.AUDITOR.value, Permission.AUDIT_READ) is True
    assert has_permission(Role.AUDITOR.value, Permission.CODE_WRITE) is False


def test_edge_ca_and_hmac_signing(tmp_path) -> None:
    ca = EdgeCertificateAuthority(str(tmp_path))
    bundle = ca.issue_agent_certificate("agent-1", "org-1")
    assert "BEGIN CERTIFICATE" in bundle["certificate_pem"]
    assert "BEGIN PRIVATE KEY" in bundle["private_key_pem"]
    assert len(bundle["fingerprint_sha256"]) == 64

    cfg = {"read_only_mode": True, "polling_interval_ms": 1000}
    sig = sign_edge_payload(cfg)
    assert verify_edge_signature(cfg, sig) is True
    assert verify_edge_signature({"read_only_mode": False}, sig) is False


def test_modbus_address_conversions_and_crc16() -> None:
    assert protocol_to_reference_address("holding_register", 0) == "40001"
    assert protocol_to_reference_address("input_register", 4) == "30005"
    assert protocol_to_reference_address("coil", 9) == "10"
    assert reference_to_protocol_address(40001) == ("holding_register", 0)
    assert reference_to_protocol_address(30005) == ("input_register", 4)

    payload = bytes.fromhex("010300000003")
    crc = compute_modbus_crc16(payload)
    assert crc.hex() == "05cb"
    assert verify_modbus_rtu_crc(payload + crc) is True
    assert verify_modbus_rtu_crc(payload + b"\x00\x00") is False


@pytest.mark.parametrize("order", ["ABCD", "CDAB", "DCBA", "BADC"])
def test_modbus_32bit_float_and_int_roundtrip(order: str) -> None:
    regs = encode_register_value(73.45, data_type="float32", byte_order=order)
    assert len(regs) == 2
    decoded = decode_register_values(regs, data_type="float32", byte_order=order)
    assert abs(float(decoded) - 73.45) < 0.01

    iregs = encode_register_value(-42000, data_type="int32", byte_order=order)
    assert decode_register_values(iregs, data_type="int32", byte_order=order) == -42000


def test_modbus_csv_roundtrip() -> None:
    csv_in = "name,register_type,protocol_address,data_type,byte_order,scale,offset,unit,writable\nlevel,input_register,0,uint16,ABCD,0.1,0,%,false\n"
    parsed = parse_register_map_csv(csv_in)
    assert len(parsed) == 1
    assert parsed[0]["reference_address"] == "30001"
    csv_out = export_register_map_csv(parsed)
    assert "30001" in csv_out


def test_network_validation_and_firewall_trace() -> None:
    nodes = [
        {"id": "ws1", "type": "workstation", "label": "WS", "ip_address": "10.10.0.5", "subnet": "10.10.0.0/24", "gateway": "10.10.0.1", "vlan_id": "10", "zone": "it"},
        {"id": "fw1", "type": "firewall", "label": "FW", "ip_address": "10.10.0.1", "subnet": "10.10.0.0/24", "gateway": "10.10.0.1", "vlan_id": "10", "zone": "dmz"},
        {"id": "plc1", "type": "plc", "label": "PLC", "ip_address": "10.20.1.10", "subnet": "10.20.1.0/24", "gateway": "10.20.1.1", "vlan_id": "20", "zone": "ot"},
    ]
    links = [
        {"id": "l1", "source": "ws1", "target": "fw1", "layer": "physical", "medium": "ethernet"},
        {"id": "l2", "source": "fw1", "target": "plc1", "layer": "physical", "medium": "ethernet"},
    ]
    vlans = [{"id": "10", "cidr": "10.10.0.0/24"}, {"id": "20", "cidr": "10.20.1.0/24"}]
    rules = [{"src_zone": "it", "dst_zone": "ot", "protocol": "tcp", "port": 502, "action": "permit"}]

    rep = validate_topology(nodes, links, vlans, rules)
    assert rep["valid"] is True
    path_res = trace_path_and_firewall(nodes, links, rules, "ws1", "plc1", "tcp", 502)
    assert path_res["reachable"] is True
    assert path_res["verdict"] == "permit"

    blocked = trace_path_and_firewall(nodes, links, rules, "ws1", "plc1", "tcp", 22)
    assert blocked["reachable"] is False
    assert "deny" in blocked["verdict"]

    clab = export_containerlab_yaml("OT Lab", nodes, links)
    assert "topology:" in clab


def test_architecture_dsl_and_scaffold_generation() -> None:
    dsl, mmd = synthesize_dsl_and_mermaid(
        "Water Plant",
        "c4_container",
        [{"id": "api", "label": "OT API", "technology": "FastAPI"}],
        [],
    )
    assert "workspace" in dsl
    assert "flowchart LR" in mmd

    files = preview_component_scaffold(
        "water_ctrl",
        [{"code": "C1", "name": "Pump Driver", "business_purpose": "Control pump", "technical_responsibility": "Modbus write"}],
    )
    assert "src/water_ctrl/pump_driver.py" in files
    assert "tests/test_pump_driver.py" in files
