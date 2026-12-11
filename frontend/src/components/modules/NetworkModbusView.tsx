"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { ActionButton, Panel, StatusBadge } from "@/components/ui/Primitives";
import { FlowCanvas } from "@/components/FlowCanvas";
import type { Edge, Node } from "@xyflow/react";

const NODE_CATALOG = [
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
];

export function NetworkStudioView({ project }: { project: any }) {
  const [topologies, setTopologies] = useState<any[]>([]);
  const [activeTopo, setActiveTopo] = useState<any>(null);
  const [topoName, setTopoName] = useState("OT Water Plant Segmented Network");
  const [newNodeLabel, setNewNodeLabel] = useState("PLC-WT-01");
  const [newNodeType, setNewNodeType] = useState("plc");
  const [newNodeIp, setNewNodeIp] = useState("10.20.1.10");
  const [newNodeSubnet, setNewNodeSubnet] = useState("10.20.1.0/24");
  const [newNodeGw, setNewNodeGw] = useState("10.20.1.1");
  const [newNodeVlan, setNewNodeVlan] = useState("20");
  const [linkSrc, setLinkSrc] = useState("");
  const [linkDst, setLinkDst] = useState("");
  const [linkLayer, setLinkLayer] = useState("physical");
  const [linkMedium, setLinkMedium] = useState("ethernet");
  const [probeHost, setProbeHost] = useState("127.0.0.1");
  const [probePort, setProbePort] = useState(15100);
  const [probeResult, setProbeResult] = useState<any>(null);
  const [clabYaml, setClabYaml] = useState("");
  const [traceRes, setTraceRes] = useState<any>(null);

  async function load() {
    if (!project) return;
    const list = await apiFetch(`/projects/${project.id}/networks`);
    setTopologies(list);
    if (list.length && !activeTopo) setActiveTopo(list[0]);
  }

  useEffect(() => {
    load();
  }, [project?.id]);

  if (!project) return <Panel title="Network Engineering Studio">Select or create a project first.</Panel>;

  async function createBaselineTopology() {
    const nodes = [
      { id: "fw1", type: "firewall", label: "OT DMZ Firewall", ip_address: "10.10.0.1", subnet: "10.10.0.0/24", gateway: "10.10.0.1", vlan_id: "10", zone: "dmz", x: 300, y: 40 },
      { id: "sw1", type: "industrial_switch", label: "OT Ring Switch", ip_address: "10.20.1.2", subnet: "10.20.1.0/24", gateway: "10.20.1.1", vlan_id: "20", zone: "ot", x: 300, y: 170 },
      { id: "plc1", type: "plc", label: "PLC-WT-01", ip_address: "10.20.1.10", subnet: "10.20.1.0/24", gateway: "10.20.1.1", vlan_id: "20", zone: "ot", x: 120, y: 300 },
      { id: "rtu1", type: "rtu", label: "GW-WT-01 (RS-485)", ip_address: "10.20.1.11", subnet: "10.20.1.0/24", gateway: "10.20.1.1", vlan_id: "20", zone: "ot", x: 480, y: 300 },
      { id: "ws1", type: "workstation", label: "Engineering Workstation", ip_address: "10.10.0.50", subnet: "10.10.0.0/24", gateway: "10.10.0.1", vlan_id: "10", zone: "it", x: 60, y: 40 },
    ];
    const links = [
      { id: "l1", source: "ws1", target: "fw1", layer: "physical", medium: "ethernet", label: "Cat6" },
      { id: "l2", source: "fw1", target: "sw1", layer: "physical", medium: "fiber", label: "Trunk VLAN 10,20" },
      { id: "l3", source: "sw1", target: "plc1", layer: "physical", medium: "ethernet", label: "Ethernet" },
      { id: "l4", source: "sw1", target: "rtu1", layer: "physical", medium: "rs485", label: "RS-485 Bus" },
      { id: "l5", source: "ws1", target: "plc1", layer: "logical", medium: "modbus_tcp", label: "Modbus TCP:502" },
    ];
    const vlans = [
      { id: "10", name: "IT-DMZ", cidr: "10.10.0.0/24" },
      { id: "20", name: "OT-Control", cidr: "10.20.1.0/24" },
    ];
    const firewall_rules = [
      { id: "r1", src_zone: "it", dst_zone: "ot", protocol: "tcp", port: 502, action: "permit" },
    ];
    const created = await apiFetch(`/projects/${project.id}/networks`, {
      method: "POST",
      body: JSON.stringify({ name: topoName, nodes, links, vlans, firewall_rules }),
    });
    await load();
    setActiveTopo(created);
  }

  async function saveUpdated(nodes: any[], links: any[]) {
    if (!activeTopo) return;
    const updated = await apiFetch(`/networks/${activeTopo.id}`, {
      method: "PUT",
      body: JSON.stringify({
        name: activeTopo.name,
        nodes,
        links,
        vlans: activeTopo.vlans,
        firewall_rules: activeTopo.firewall_rules,
      }),
    });
    setActiveTopo(updated);
    await load();
  }

  async function addNode() {
    if (!activeTopo) return;
    const id = `n_${Date.now().toString().slice(-4)}`;
    const nodes = [
      ...activeTopo.nodes,
      {
        id,
        type: newNodeType,
        label: newNodeLabel,
        ip_address: newNodeIp,
        subnet: newNodeSubnet,
        gateway: newNodeGw,
        vlan_id: newNodeVlan,
        zone: ["plc", "rtu", "sensor", "modbus_device"].includes(newNodeType) ? "ot" : "it",
        x: 150 + (activeTopo.nodes.length % 4) * 160,
        y: 80 + Math.floor(activeTopo.nodes.length / 4) * 120,
      },
    ];
    await saveUpdated(nodes, activeTopo.links);
  }

  async function addLink() {
    if (!activeTopo || !linkSrc || !linkDst) return;
    const links = [
      ...activeTopo.links,
      {
        id: `l_${Date.now().toString().slice(-4)}`,
        source: linkSrc,
        target: linkDst,
        layer: linkLayer,
        medium: linkMedium,
        label: `${linkLayer}:${linkMedium}`,
      },
    ];
    await saveUpdated(activeTopo.nodes, links);
  }

  async function runProbe() {
    const res = await apiFetch(`/projects/${project.id}/network-probe`, {
      method: "POST",
      body: JSON.stringify({ host: probeHost, port: Number(probePort), protocol: "tcp" }),
    });
    setProbeResult(res);
  }

  async function runPathTrace() {
    if (!activeTopo || activeTopo.nodes.length < 2) return;
    const res = await apiFetch(`/networks/${activeTopo.id}/trace`, {
      method: "POST",
      body: JSON.stringify({
        source_id: activeTopo.nodes[activeTopo.nodes.length - 1].id,
        target_id: activeTopo.nodes[2]?.id || activeTopo.nodes[0].id,
        protocol: "tcp",
        port: 502,
      }),
    });
    setTraceRes(res);
  }

  async function exportClab() {
    if (!activeTopo) return;
    const res = await apiFetch(`/networks/${activeTopo.id}/export/containerlab`);
    setClabYaml(res.yaml);
  }

  const flowNodes: Node[] = (activeTopo?.nodes || []).map((n: any, idx: number) => ({
    id: n.id,
    position: { x: n.x ?? (idx % 4) * 180, y: n.y ?? Math.floor(idx / 4) * 120 },
    data: { label: `${n.label}\n[${n.type}] ${n.ip_address || ""}` },
    style: {
      background: "#131e31",
      color: "#e2e8f0",
      border: "1px solid #06b6d4",
      borderRadius: 8,
      fontSize: 11,
      fontFamily: "JetBrains Mono, monospace",
      padding: 8,
      width: 170,
    },
  }));

  const flowEdges: Edge[] = (activeTopo?.links || []).map((l: any) => ({
    id: l.id,
    source: l.source,
    target: l.target,
    label: l.label || l.medium,
    animated: l.layer === "logical",
    style: {
      stroke: l.layer === "logical" ? "#f59e0b" : l.medium === "rs485" ? "#10b981" : "#38bdf8",
      strokeDasharray: l.layer === "logical" ? "5 5" : undefined,
    },
  }));

  return (
    <div className="space-y-4">
      <Panel
        title={`Network Engineering Studio — ${project.name}`}
        subtitle="Segmented IT/OT IPv4, VLAN, physical vs logical topology designer & live socket diagnostics"
        actions={
          <div className="flex gap-2">
            <input
              value={topoName}
              onChange={(e) => setTopoName(e.target.value)}
              className="px-2.5 py-1 rounded border text-xs"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
            <ActionButton onClick={createBaselineTopology}>+ Create Segmented OT Topology</ActionButton>
          </div>
        }
      >
        <div className="flex flex-wrap gap-2">
          {topologies.map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveTopo(t)}
              className={`px-3 py-1.5 rounded border text-xs font-mono cursor-pointer ${
                activeTopo?.id === t.id ? "border-cyan-500 bg-cyan-500/15" : ""
              }`}
              style={{ borderColor: activeTopo?.id === t.id ? undefined : "var(--border-subtle)" }}
            >
              {t.name}
            </button>
          ))}
        </div>
      </Panel>

      {activeTopo && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-8 space-y-4">
            <Panel
              title="Interactive Topology Canvas (Physical = Solid, Logical = Dashed)"
              actions={
                <div className="flex gap-2">
                  <ActionButton onClick={runPathTrace} variant="secondary">
                    Trace Firewall Path
                  </ActionButton>
                  <ActionButton onClick={exportClab} variant="secondary">
                    Export Containerlab YAML
                  </ActionButton>
                </div>
              }
            >
              <FlowCanvas nodes={flowNodes} edges={flowEdges} height={380} />
              {traceRes && (
                <div className="mt-2 p-2.5 rounded border text-xs font-mono" style={{ borderColor: "var(--border-subtle)" }}>
                  Path: {(traceRes.path_labels || []).join(" → ")} | Verdict:{" "}
                  <StatusBadge label={traceRes.verdict} tone={traceRes.reachable ? "ok" : "crit"} />
                </div>
              )}
              {clabYaml && (
                <pre className="mt-2 p-2.5 rounded bg-[#060a10] text-cyan-300 text-xs font-mono overflow-x-auto">
                  {clabYaml}
                </pre>
              )}
            </Panel>
          </div>

          <div className="lg:col-span-4 space-y-4">
            <Panel title="Add Node & Link">
              <div className="space-y-2 text-xs">
                <select
                  value={newNodeType}
                  onChange={(e) => setNewNodeType(e.target.value)}
                  className="w-full px-2 py-1.5 rounded border font-mono"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                >
                  {NODE_CATALOG.map((nt) => (
                    <option key={nt} value={nt}>
                      {nt}
                    </option>
                  ))}
                </select>
                <input
                  value={newNodeLabel}
                  onChange={(e) => setNewNodeLabel(e.target.value)}
                  placeholder="Node label"
                  className="w-full px-2 py-1.5 rounded border"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
                <div className="grid grid-cols-2 gap-1.5">
                  <input
                    value={newNodeIp}
                    onChange={(e) => setNewNodeIp(e.target.value)}
                    placeholder="IP Address"
                    className="px-2 py-1 rounded border font-mono"
                    style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                  />
                  <input
                    value={newNodeSubnet}
                    onChange={(e) => setNewNodeSubnet(e.target.value)}
                    placeholder="CIDR"
                    className="px-2 py-1 rounded border font-mono"
                    style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                  />
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  <input
                    value={newNodeGw}
                    onChange={(e) => setNewNodeGw(e.target.value)}
                    placeholder="Gateway"
                    className="px-2 py-1 rounded border font-mono"
                    style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                  />
                  <input
                    value={newNodeVlan}
                    onChange={(e) => setNewNodeVlan(e.target.value)}
                    placeholder="VLAN ID"
                    className="px-2 py-1 rounded border font-mono"
                    style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                  />
                </div>
                <ActionButton onClick={addNode}>Add Component Node</ActionButton>

                <div className="pt-2 border-t space-y-1.5" style={{ borderColor: "var(--border-subtle)" }}>
                  <div className="grid grid-cols-2 gap-1.5">
                    <select
                      value={linkSrc}
                      onChange={(e) => setLinkSrc(e.target.value)}
                      className="px-2 py-1 rounded border font-mono"
                      style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                    >
                      <option value="">Source</option>
                      {activeTopo.nodes.map((n: any) => (
                        <option key={n.id} value={n.id}>
                          {n.label}
                        </option>
                      ))}
                    </select>
                    <select
                      value={linkDst}
                      onChange={(e) => setLinkDst(e.target.value)}
                      className="px-2 py-1 rounded border font-mono"
                      style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                    >
                      <option value="">Target</option>
                      {activeTopo.nodes.map((n: any) => (
                        <option key={n.id} value={n.id}>
                          {n.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="grid grid-cols-2 gap-1.5">
                    <select
                      value={linkLayer}
                      onChange={(e) => setLinkLayer(e.target.value)}
                      className="px-2 py-1 rounded border"
                      style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                    >
                      <option value="physical">Physical</option>
                      <option value="logical">Logical</option>
                    </select>
                    <select
                      value={linkMedium}
                      onChange={(e) => setLinkMedium(e.target.value)}
                      className="px-2 py-1 rounded border"
                      style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                    >
                      <option value="ethernet">Ethernet</option>
                      <option value="rs485">RS-485 Serial</option>
                      <option value="fiber">Fiber</option>
                      <option value="modbus_tcp">Modbus TCP</option>
                    </select>
                  </div>
                  <ActionButton onClick={addLink} variant="secondary">
                    Connect Link
                  </ActionButton>
                </div>
              </div>
            </Panel>

            <Panel title="Validation & Live Socket Diagnostics">
              <div className="space-y-2 text-xs">
                <StatusBadge
                  label={activeTopo.validation_report?.valid ? "TOPOLOGY VALID" : "TOPOLOGY ERRORS"}
                  tone={activeTopo.validation_report?.valid ? "ok" : "crit"}
                />
                {(activeTopo.validation_report?.errors || []).map((e: any, i: number) => (
                  <div key={i} className="text-rose-400 font-mono">
                    [{e.code}] {e.message}
                  </div>
                ))}
                {(activeTopo.validation_report?.warnings || []).map((w: any, i: number) => (
                  <div key={i} className="text-amber-400 font-mono">
                    [{w.code}] {w.message}
                  </div>
                ))}

                <div className="pt-2 border-t flex gap-1.5" style={{ borderColor: "var(--border-subtle)" }}>
                  <input
                    value={probeHost}
                    onChange={(e) => setProbeHost(e.target.value)}
                    className="flex-1 px-2 py-1 rounded border font-mono"
                    style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                  />
                  <input
                    type="number"
                    value={probePort}
                    onChange={(e) => setProbePort(Number(e.target.value))}
                    className="w-20 px-2 py-1 rounded border font-mono"
                    style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                  />
                  <ActionButton onClick={runProbe}>TCP Probe</ActionButton>
                </div>
                {probeResult && (
                  <div className="font-mono text-[11px]">
                    {probeResult.reachable ? "✅ REACHABLE" : "❌ UNREACHABLE"} ({probeResult.latency_ms} ms){" "}
                    {probeResult.error || ""}
                  </div>
                )}
              </div>
            </Panel>
          </div>
        </div>
      )}
    </div>
  );
}

export function ModbusWorkbenchView({ project }: { project: any }) {
  const [devices, setDevices] = useState<any[]>([]);
  const [selectedDevId, setSelectedDevId] = useState("");
  const [regType, setRegType] = useState("holding_register");
  const [op, setOp] = useState("read");
  const [address, setAddress] = useState(0);
  const [isRefAddr, setIsRefAddr] = useState(false);
  const [count, setCount] = useState(4);
  const [writeVal, setWriteVal] = useState("750");
  const [dataType, setDataType] = useState("uint16");
  const [byteOrder, setByteOrder] = useState("ABCD");
  const [scale, setScale] = useState(1.0);
  const [lastResult, setLastResult] = useState<any>(null);
  const [logs, setLogs] = useState<any[]>([]);
  const [csvImport, setCsvImport] = useState(
    "name,register_type,protocol_address,data_type,byte_order,scale,offset,unit,writable\ntank_level,input_register,0,uint16,ABCD,0.1,0,%,false\npump_speed,holding_register,0,uint16,ABCD,0.1,0,%,true"
  );
  const [addrConv, setAddrConv] = useState<any>(null);

  async function load() {
    if (!project) return;
    const [devs, frameLogs] = await Promise.all([
      apiFetch(`/projects/${project.id}/devices`),
      apiFetch(`/projects/${project.id}/modbus/logs`),
    ]);
    setDevices(devs);
    setLogs(frameLogs);
    if (devs.length && !selectedDevId) {
      const tcpDev = devs.find((d: any) => d.protocol === "modbus_tcp");
      setSelectedDevId((tcpDev || devs[0]).id);
    }
  }

  useEffect(() => {
    load();
  }, [project?.id]);

  if (!project) return <Panel title="Modbus & RS-485 Workbench">Select or create a project first.</Panel>;

  const activeDevice = devices.find((d) => d.id === selectedDevId);

  async function startStop(devId: string, action: "start" | "stop") {
    await apiFetch(`/projects/${project.id}/modbus/devices/${devId}/${action}`, { method: "POST" });
    await load();
  }

  async function runModbus() {
    const res = await apiFetch(`/projects/${project.id}/modbus/execute`, {
      method: "POST",
      body: JSON.stringify({
        device_id: selectedDevId || null,
        register_type: regType,
        operation: op,
        address: Number(address),
        is_reference_address: isRefAddr,
        count: Number(count),
        values: op === "write" ? [Number(writeVal)] : [],
        data_type: dataType,
        byte_order: byteOrder,
        scale: Number(scale),
      }),
    });
    setLastResult(res);
    await load();
  }

  async function convertAddress() {
    const res = await apiFetch("/modbus/tools/convert-address", {
      method: "POST",
      body: JSON.stringify(
        isRefAddr
          ? { reference_address: Number(address) }
          : { register_type: regType, protocol_address: Number(address) }
      ),
    });
    setAddrConv(res);
  }

  async function importCsv() {
    if (!selectedDevId) return;
    await apiFetch(`/projects/${project.id}/modbus/devices/${selectedDevId}/registers/import`, {
      method: "POST",
      body: JSON.stringify({ format: "csv", content: csvImport }),
    });
    await load();
  }

  return (
    <div className="space-y-4">
      <Panel title={`Modbus TCP & RTU / RS-485 Workbench — ${project.name}`}>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {devices.map((d) => (
            <div
              key={d.id}
              onClick={() => setSelectedDevId(d.id)}
              className={`p-3 rounded border cursor-pointer text-xs space-y-1.5 ${
                selectedDevId === d.id ? "ring-1 ring-cyan-500" : ""
              }`}
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold">{d.name}</span>
                <StatusBadge
                  label={d.status}
                  tone={d.status === "simulated_running" ? "ok" : d.status === "faulted" ? "crit" : "warn"}
                />
              </div>
              <div className="font-mono opacity-80">
                {d.protocol.toUpperCase()} • Unit {d.unit_id} •{" "}
                {d.protocol === "modbus_rtu" ? d.serial_port || "virtual-pty" : `${d.host}:${d.port}`}
              </div>
              {d.source_mode === "simulated" && (
                <div className="flex gap-1.5 pt-1">
                  <ActionButton onClick={() => startStop(d.id, "start")} variant="success">
                    Start Server
                  </ActionButton>
                  <ActionButton onClick={() => startStop(d.id, "stop")} variant="secondary">
                    Stop
                  </ActionButton>
                </div>
              )}
            </div>
          ))}
        </div>
      </Panel>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <Panel title="Protocol Client & Register Decoder" className="lg:col-span-5 space-y-3 text-xs">
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="block mb-1">Operation</label>
              <select
                value={op}
                onChange={(e) => setOp(e.target.value)}
                className="w-full px-2 py-1.5 rounded border"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              >
                <option value="read">Read (FC01/02/03/04)</option>
                <option value="write">Write (FC05/06/15/16)</option>
              </select>
            </div>
            <div>
              <label className="block mb-1">Register Space</label>
              <select
                value={regType}
                onChange={(e) => setRegType(e.target.value)}
                className="w-full px-2 py-1.5 rounded border"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              >
                <option value="holding_register">Holding Register (4xxxx)</option>
                <option value="input_register">Input Register (3xxxx)</option>
                <option value="coil">Coil (0xxxx)</option>
                <option value="discrete_input">Discrete Input (1xxxx)</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="block mb-1">Address</label>
              <input
                type="number"
                value={address}
                onChange={(e) => setAddress(Number(e.target.value))}
                className="w-full px-2 py-1.5 rounded border font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
            </div>
            <div>
              <label className="block mb-1">Count</label>
              <input
                type="number"
                value={count}
                onChange={(e) => setCount(Number(e.target.value))}
                className="w-full px-2 py-1.5 rounded border font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
            </div>
            <div>
              <label className="block mb-1">Write Value</label>
              <input
                value={writeVal}
                onChange={(e) => setWriteVal(e.target.value)}
                className="w-full px-2 py-1.5 rounded border font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2">
            <select
              value={dataType}
              onChange={(e) => setDataType(e.target.value)}
              className="px-2 py-1.5 rounded border font-mono"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              <option value="uint16">UINT16</option>
              <option value="int16">INT16</option>
              <option value="uint32">UINT32</option>
              <option value="int32">INT32</option>
              <option value="float32">FLOAT32</option>
            </select>
            <select
              value={byteOrder}
              onChange={(e) => setByteOrder(e.target.value)}
              className="px-2 py-1.5 rounded border font-mono"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              <option value="ABCD">ABCD (Big)</option>
              <option value="CDAB">CDAB (WordSwap)</option>
              <option value="DCBA">DCBA (Little)</option>
              <option value="BADC">BADC (ByteSwap)</option>
            </select>
            <input
              type="number"
              step="0.01"
              value={scale}
              onChange={(e) => setScale(Number(e.target.value))}
              placeholder="Scale"
              className="px-2 py-1.5 rounded border font-mono"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
          </div>

          <label className="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={isRefAddr} onChange={(e) => setIsRefAddr(e.target.checked)} />
            <span>Treat address as 1-based Documentation Reference (e.g. 40001)</span>
          </label>

          <div className="flex gap-2">
            <ActionButton onClick={runModbus} variant="primary">
              Execute Modbus Request
            </ActionButton>
            <ActionButton onClick={convertAddress} variant="secondary">
              Convert Address
            </ActionButton>
          </div>

          {addrConv && (
            <div className="p-2 rounded border font-mono text-[11px]" style={{ borderColor: "var(--border-subtle)" }}>
              Protocol Addr: {addrConv.protocol_address} ⇄ Doc Ref: {addrConv.reference_address} ({addrConv.register_type})
            </div>
          )}

          {lastResult && (
            <div className="p-3 rounded border font-mono space-y-1" style={{ backgroundColor: "#060a10", borderColor: "var(--border-subtle)" }}>
              <div className="flex items-center justify-between">
                <StatusBadge label={lastResult.success ? "SUCCESS" : "ERROR"} tone={lastResult.success ? "ok" : "crit"} />
                <span>{lastResult.latency_ms} ms • CRC {lastResult.crc_valid ? "OK" : "FAIL"}</span>
              </div>
              {lastResult.error && <div className="text-rose-400">{lastResult.error}</div>}
              <div>Raw: {JSON.stringify(lastResult.raw_values)}</div>
              <div>Decoded: {JSON.stringify(lastResult.decoded_value)} (Ref {lastResult.reference_address})</div>
              {lastResult.frames?.map((f: any, idx: number) => (
                <div key={idx} className="text-cyan-300 text-[11px]">
                  {f.direction}: {f.hex}
                </div>
              ))}
            </div>
          )}
        </Panel>

        <Panel title="Raw Hex Communication History & Register Map" className="lg:col-span-7 space-y-3 text-xs">
          <div className="max-h-56 overflow-y-auto space-y-1 font-mono text-[11px]">
            {logs.map((l) => (
              <div
                key={l.id}
                className="p-2 rounded border flex flex-wrap items-center justify-between gap-2"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              >
                <div>
                  <StatusBadge label={`${l.protocol.toUpperCase()} ${l.direction}`} tone={l.error_code ? "crit" : "info"} />{" "}
                  <span className="ml-1 text-cyan-300">{l.raw_hex}</span>
                </div>
                <span className="opacity-75">
                  {l.decoded_summary} • CRC:{l.crc_valid ? "OK" : "ERR"} • {l.latency_ms}ms
                </span>
              </div>
            ))}
          </div>

          <div className="pt-2 border-t space-y-2" style={{ borderColor: "var(--border-subtle)" }}>
            <div className="font-semibold">
              Register Map ({activeDevice?.register_map?.length || 0} registers) — CSV Import
            </div>
            <textarea
              value={csvImport}
              onChange={(e) => setCsvImport(e.target.value)}
              rows={3}
              className="w-full p-2 rounded border font-mono text-[11px]"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
            <ActionButton onClick={importCsv} variant="secondary">
              Import CSV Register Map to Device
            </ActionButton>
          </div>
        </Panel>
      </div>
    </div>
  );
}
