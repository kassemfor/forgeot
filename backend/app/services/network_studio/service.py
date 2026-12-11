"""Module 4: Network Engineering Studio (IPv4/CIDR/VLAN/Firewall validation, live TCP/UDP/DNS probes, Containerlab export)."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import time
from collections import deque
from typing import Any

import yaml

VALID_NODE_TYPES = {
    "router",
    "switch",
    "industrial_switch",
    "firewall",
    "plc",
    "rtu",
    "gateway",
    "sensor",
    "server",
    "hmi",
    "workstation",
    "modbus_device",
    "edge_agent",
}


def validate_topology(
    nodes: list[dict[str, Any]],
    links: list[dict[str, Any]],
    vlans: list[dict[str, Any]],
    firewall_rules: list[dict[str, Any]],
) -> dict[str, Any]:
    """Perform deterministic TCP/IP, subnetting, VLAN, physical/logical link, and IEC 62443 OT segmentation checks."""
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    node_map = {n["id"]: n for n in nodes if "id" in n}
    seen_ips: dict[str, str] = {}
    vlan_map = {str(v.get("id")): v for v in vlans}

    for node in nodes:
        nid = node.get("id", "unknown")
        ntype = node.get("type", "")
        if ntype not in VALID_NODE_TYPES:
            warnings.append({"node_id": nid, "code": "UNKNOWN_NODE_TYPE", "message": f"Non-standard node type: {ntype}"})

        ip_str = node.get("ip_address")
        cidr_str = node.get("subnet")
        vlan_id = str(node.get("vlan_id", ""))

        if ip_str:
            try:
                ip_obj = ipaddress.ip_address(ip_str)
                if ip_str in seen_ips:
                    errors.append(
                        {
                            "node_id": nid,
                            "code": "DUPLICATE_IP",
                            "message": f"IP {ip_str} collides with node {seen_ips[ip_str]}",
                        }
                    )
                seen_ips[ip_str] = nid

                if cidr_str:
                    net = ipaddress.ip_network(cidr_str, strict=False)
                    if ip_obj not in net:
                        errors.append(
                            {
                                "node_id": nid,
                                "code": "IP_OUTSIDE_SUBNET",
                                "message": f"IP {ip_str} is outside configured subnet {cidr_str}",
                            }
                        )
                    gw_str = node.get("gateway")
                    if gw_str:
                        gw_ip = ipaddress.ip_address(gw_str)
                        if gw_ip not in net:
                            errors.append(
                                {
                                    "node_id": nid,
                                    "code": "GATEWAY_UNREACHABLE",
                                    "message": f"Default gateway {gw_str} is not inside {cidr_str}",
                                }
                            )
            except ValueError as exc:
                errors.append({"node_id": nid, "code": "INVALID_IP_OR_CIDR", "message": str(exc)})

        if vlan_id and vlans and vlan_id not in vlan_map:
            warnings.append({"node_id": nid, "code": "UNDECLARED_VLAN", "message": f"VLAN {vlan_id} not declared in VLAN table"})

    # Check overlapping VLAN subnets
    parsed_nets: list[tuple[str, ipaddress.IPv4Network | ipaddress.IPv6Network]] = []
    for v in vlans:
        if v.get("cidr"):
            try:
                net = ipaddress.ip_network(v["cidr"], strict=False)
                for prev_id, prev_net in parsed_nets:
                    if net.overlaps(prev_net):
                        errors.append(
                            {
                                "node_id": str(v.get("id")),
                                "code": "SUBNET_OVERLAP",
                                "message": f"VLAN {v.get('id')} ({net}) overlaps with VLAN {prev_id} ({prev_net})",
                            }
                        )
                parsed_nets.append((str(v.get("id")), net))
            except ValueError as exc:
                errors.append({"node_id": str(v.get("id")), "code": "INVALID_VLAN_CIDR", "message": str(exc)})

    # Validate Physical vs Logical links and IT/OT Zone Separation
    ot_types = {"plc", "rtu", "sensor", "modbus_device"}
    it_types = {"workstation", "server"}
    for link in links:
        src = node_map.get(link.get("source"))
        dst = node_map.get(link.get("target"))
        if not src or not dst:
            errors.append({"node_id": link.get("id", ""), "code": "BROKEN_LINK", "message": "Link references missing node"})
            continue
        layer = link.get("layer", "physical")
        medium = link.get("medium", "ethernet")
        if layer == "physical" and medium == "rs485" and src.get("type") not in {"plc", "rtu", "gateway", "modbus_device", "sensor", "edge_agent"}:
            warnings.append({"node_id": link.get("id", ""), "code": "RS485_MISMATCH", "message": f"RS-485 serial link attached to non-serial node {src.get('label', src['id'])}"})
        if (src.get("type") in ot_types and dst.get("type") in it_types) or (dst.get("type") in ot_types and src.get("type") in it_types):
            if layer == "physical":
                warnings.append(
                    {
                        "node_id": link.get("id", ""),
                        "code": "IEC62443_DIRECT_IT_OT_LINK",
                        "message": f"Direct physical link between IT ({src.get('label')}) and OT ({dst.get('label')}); route through firewall/DMZ gateway.",
                    }
                )

    return {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "node_count": len(nodes),
        "physical_links": sum(1 for l in links if l.get("layer", "physical") == "physical"),
        "logical_links": sum(1 for l in links if l.get("layer") == "logical"),
        "firewall_rules": len(firewall_rules),
    }


def trace_path_and_firewall(
    nodes: list[dict[str, Any]],
    links: list[dict[str, Any]],
    firewall_rules: list[dict[str, Any]],
    source_id: str,
    target_id: str,
    protocol: str = "tcp",
    port: int = 502,
) -> dict[str, Any]:
    """Find shortest path across topology and evaluate firewall rules along the route."""
    adj: dict[str, list[str]] = {}
    for l in links:
        s, t = l.get("source"), l.get("target")
        if s and t:
            adj.setdefault(s, []).append(t)
            adj.setdefault(t, []).append(s)

    q = deque([[source_id]])
    visited = {source_id}
    path: list[str] = []
    while q:
        cur = q.popleft()
        if cur[-1] == target_id:
            path = cur
            break
        for nxt in adj.get(cur[-1], []):
            if nxt not in visited:
                visited.add(nxt)
                q.append([*cur, nxt])

    if not path:
        return {"reachable": False, "path": [], "verdict": "no_route", "matched_rule": None}

    node_map = {n["id"]: n for n in nodes}
    src_node = node_map.get(source_id, {})
    dst_node = node_map.get(target_id, {})
    src_zone = src_node.get("zone", "any")
    dst_zone = dst_node.get("zone", "any")

    has_firewall = any(node_map.get(nid, {}).get("type") == "firewall" for nid in path)
    matched = None
    verdict = "permit_direct"
    if has_firewall and firewall_rules:
        verdict = "deny_implicit"
        for rule in firewall_rules:
            r_src = rule.get("src_zone", "any")
            r_dst = rule.get("dst_zone", "any")
            r_proto = rule.get("protocol", "any").lower()
            r_port = rule.get("port")
            if (r_src in {"any", src_zone}) and (r_dst in {"any", dst_zone}) and (r_proto in {"any", protocol.lower()}) and (r_port in {None, 0, port}):
                matched = rule
                verdict = rule.get("action", "deny").lower()
                break

    return {
        "reachable": verdict.startswith("permit"),
        "path": path,
        "path_labels": [node_map.get(nid, {}).get("label", nid) for nid in path],
        "passes_firewall": has_firewall,
        "verdict": verdict,
        "matched_rule": matched,
    }


async def run_live_network_probe(host: str, port: int, protocol: str = "tcp", timeout_sec: float = 2.0) -> dict[str, Any]:
    """Execute a genuine TCP connect, UDP send, or DNS resolution probe."""
    t0 = time.perf_counter()
    resolved_ip = None
    try:
        resolved_ip = socket.gethostbyname(host)
    except Exception as exc:
        return {
            "host": host,
            "port": port,
            "protocol": protocol,
            "reachable": False,
            "resolved_ip": None,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "error": f"DNS resolution failed: {exc}",
        }

    if protocol.lower() == "dns":
        return {
            "host": host,
            "port": 53,
            "protocol": "dns",
            "reachable": True,
            "resolved_ip": resolved_ip,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "error": None,
        }

    if protocol.lower() == "udp":
        def _udp_probe() -> tuple[bool, str | None]:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(timeout_sec)
            try:
                sock.sendto(b"\x00", (resolved_ip, port))
                return True, None
            except Exception as e:
                return False, str(e)
            finally:
                sock.close()

        ok, err = await asyncio.to_thread(_udp_probe)
        return {
            "host": host,
            "port": port,
            "protocol": "udp",
            "reachable": ok,
            "resolved_ip": resolved_ip,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "error": err,
        }

    # Genuine TCP connect probe
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(resolved_ip, port),
            timeout=timeout_sec,
        )
        writer.close()
        await writer.wait_closed()
        return {
            "host": host,
            "port": port,
            "protocol": "tcp",
            "reachable": True,
            "resolved_ip": resolved_ip,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "error": None,
        }
    except Exception as exc:
        return {
            "host": host,
            "port": port,
            "protocol": "tcp",
            "reachable": False,
            "resolved_ip": resolved_ip,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "error": str(exc),
        }


def export_containerlab_yaml(name: str, nodes: list[dict[str, Any]], links: list[dict[str, Any]]) -> str:
    """Export topology as a Containerlab-compatible .clab.yml file."""
    clab_nodes: dict[str, Any] = {}
    for n in nodes:
        nid = str(n.get("label") or n["id"]).replace(" ", "_").lower()
        clab_nodes[nid] = {
            "kind": "linux",
            "image": "ubuntu:24.04" if n.get("type") in {"workstation", "server", "router", "firewall"} else "python:3.13-slim",
            "labels": {"forgeot_type": n.get("type", "node"), "ip": n.get("ip_address", ""), "vlan": str(n.get("vlan_id", ""))},
        }
    id_to_key = {n["id"]: str(n.get("label") or n["id"]).replace(" ", "_").lower() for n in nodes}
    clab_links = []
    for idx, l in enumerate(links):
        if l.get("layer", "physical") != "physical":
            continue
        s = id_to_key.get(l.get("source"))
        t = id_to_key.get(l.get("target"))
        if s and t:
            clab_links.append({"endpoints": [f"{s}:eth{idx+1}", f"{t}:eth{idx+1}"]})
    doc = {"name": name.replace(" ", "-").lower(), "topology": {"nodes": clab_nodes, "links": clab_links}}
    return yaml.safe_dump(doc, sort_keys=False)
