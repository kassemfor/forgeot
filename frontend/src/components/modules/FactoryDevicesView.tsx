"use client";

import React, { useEffect, useState } from "react";
import { apiFetch, getStoredToken, WS_BASE } from "@/lib/api";
import { ActionButton, Panel, StatusBadge } from "@/components/ui/Primitives";
import { FlowCanvas } from "@/components/FlowCanvas";
import type { Edge, Node } from "@xyflow/react";

export function VirtualFactoryView({ project }: { project: any }) {
  const [factories, setFactories] = useState<any[]>([]);
  const [activeFactory, setActiveFactory] = useState<any>(null);
  const [scenario, setScenario] = useState("water_treatment");
  const [faultType, setFaultType] = useState("overtemperature");
  const [liveSnap, setLiveSnap] = useState<any>(null);
  const [alarms, setAlarms] = useState<any[]>([]);
  const [telemetry, setTelemetry] = useState<any[]>([]);

  async function load() {
    if (!project) return;
    const [flist, al, tl] = await Promise.all([
      apiFetch(`/projects/${project.id}/factories`),
      apiFetch(`/projects/${project.id}/alarms`),
      apiFetch(`/projects/${project.id}/telemetry?limit=40`),
    ]);
    setFactories(flist);
    setAlarms(al);
    setTelemetry(tl);
    if (flist.length) {
      const target = activeFactory ? flist.find((f: any) => f.id === activeFactory.id) || flist[0] : flist[0];
      setActiveFactory(target);
      setLiveSnap({ process_state: target.process_state, active_faults: target.active_faults, tick_count: target.tick_count });
    }
  }

  useEffect(() => {
    load();
  }, [project?.id]);

  useEffect(() => {
    if (!project) return;
    const token = getStoredToken() || "";
    const ws = new WebSocket(`${WS_BASE}/api/v1/ws/factory/${project.id}?token=${encodeURIComponent(token)}`);
    ws.onmessage = (ev) => {
      try {
        const snap = JSON.parse(ev.data);
        setLiveSnap(snap);
      } catch {}
    };
    return () => ws.close();
  }, [project?.id]);

  if (!project) return <Panel title="Virtual Industrial Factory">Select or create a project first.</Panel>;

  async function provisionScenario() {
    const res = await apiFetch(`/projects/${project.id}/factories`, {
      method: "POST",
      body: JSON.stringify({ scenario_type: scenario }),
    });
    await load();
    setActiveFactory(res);
  }

  async function control(action: string) {
    if (!activeFactory) return;
    const res = await apiFetch(`/factories/${activeFactory.id}/control/${action}`, { method: "POST" });
    if (res.snapshot) setLiveSnap(res.snapshot);
    await load();
  }

  async function injectFault() {
    if (!activeFactory) return;
    const res = await apiFetch(`/factories/${activeFactory.id}/faults/inject`, {
      method: "POST",
      body: JSON.stringify({ fault_type: faultType, reason: "Operator fault injection test" }),
    });
    if (res.snapshot) setLiveSnap(res.snapshot);
    await load();
  }

  async function recoverFaults() {
    if (!activeFactory) return;
    const res = await apiFetch(`/factories/${activeFactory.id}/faults/recover`, { method: "POST" });
    if (res.snapshot) setLiveSnap(res.snapshot);
    await load();
  }

  const stateObj = liveSnap?.process_state || activeFactory?.process_state || {};
  const graph = activeFactory?.graph || { nodes: [], edges: [] };
  const flowNodes: Node[] = (graph.nodes || []).map((n: any, idx: number) => ({
    id: n.id,
    position: { x: n.x ?? (idx % 4) * 180, y: n.y ?? Math.floor(idx / 4) * 120 },
    data: { label: `${n.label}\n(${n.type})` },
    style: {
      background: "#121f33",
      color: "#f1f5f9",
      border: "1px solid #10b981",
      borderRadius: 8,
      fontSize: 11,
      fontFamily: "JetBrains Mono, monospace",
      padding: 8,
      width: 165,
    },
  }));
  const flowEdges: Edge[] = (graph.edges || []).map((e: any) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    label: e.label,
    animated: activeFactory?.status === "running",
    style: { stroke: "#06b6d4" },
  }));

  return (
    <div className="space-y-4">
      <Panel
        title={`Virtual Industrial Factory & Digital Twin — ${project.name}`}
        subtitle="Coupled process physics synchronized in real time with PyModbus TCP/RTU servers"
        actions={
          <div className="flex flex-wrap gap-2">
            <select
              value={scenario}
              onChange={(e) => setScenario(e.target.value)}
              className="px-2.5 py-1.5 rounded border text-xs"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              <option value="water_treatment">1. Water Treatment & Pumping Station</option>
              <option value="conveyor_production">2. Industrial Production & Conveyor System</option>
              <option value="thermal_tank_flow">3. Thermal Reactor, Tank, Pressure & Flow</option>
            </select>
            <ActionButton onClick={provisionScenario}>+ Provision Scenario</ActionButton>
          </div>
        }
      >
        <div className="flex flex-wrap gap-2">
          {factories.map((f) => (
            <button
              key={f.id}
              onClick={() => {
                setActiveFactory(f);
                setLiveSnap({ process_state: f.process_state, active_faults: f.active_faults, tick_count: f.tick_count });
              }}
              className={`px-3 py-1.5 rounded border text-xs font-mono cursor-pointer flex items-center gap-2 ${
                activeFactory?.id === f.id ? "border-cyan-500 bg-cyan-500/15" : ""
              }`}
              style={{ borderColor: activeFactory?.id === f.id ? undefined : "var(--border-subtle)" }}
            >
              <span>{f.name}</span>
              <StatusBadge label={f.status} tone={f.status === "running" ? "ok" : "warn"} />
            </button>
          ))}
        </div>
      </Panel>

      {activeFactory && (
        <>
          <Panel
            title={`Process Controls & Live Telemetry (Tick #${liveSnap?.tick_count ?? activeFactory.tick_count})`}
            actions={
              <div className="flex flex-wrap gap-1.5">
                <ActionButton onClick={() => control("start")} variant="success">
                  Start Twin
                </ActionButton>
                <ActionButton onClick={() => control("step")} variant="primary">
                  Step 1x
                </ActionButton>
                <ActionButton onClick={() => control("pause")} variant="secondary">
                  Pause
                </ActionButton>
                <ActionButton onClick={() => control("reset")} variant="secondary">
                  Reset
                </ActionButton>
                <select
                  value={faultType}
                  onChange={(e) => setFaultType(e.target.value)}
                  className="px-2 py-1 rounded border text-xs font-mono"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                >
                  <option value="overtemperature">Overtemperature</option>
                  <option value="pressure_alarm">Pressure Alarm</option>
                  <option value="pump_failure">Pump / Motor Failure</option>
                  <option value="sensor_failure">Sensor Failure</option>
                  <option value="timeout">Modbus Timeout</option>
                  <option value="crc_error">RS-485 CRC Error</option>
                  <option value="invalid_register">Invalid Register Fault</option>
                  <option value="disconnect">Device Disconnect</option>
                </select>
                <ActionButton onClick={injectFault} variant="danger">
                  Inject Fault
                </ActionButton>
                <ActionButton onClick={recoverFaults} variant="success">
                  Recover All
                </ActionButton>
              </div>
            }
          >
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-2.5">
              {Object.entries(stateObj).map(([k, v]) => (
                <div
                  key={k}
                  className="p-2.5 rounded border"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                >
                  <div className="text-[10px] uppercase font-mono opacity-75">{k}</div>
                  <div className="text-base font-bold font-mono text-cyan-400 mt-0.5">{String(v)}</div>
                </div>
              ))}
            </div>
          </Panel>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <Panel title="Virtual Factory P&ID Topology" className="lg:col-span-8">
              <FlowCanvas nodes={flowNodes} edges={flowEdges} height={340} />
            </Panel>

            <Panel title="Alarms & Recent Historian Samples" className="lg:col-span-4 space-y-3">
              <div className="space-y-1.5 max-h-40 overflow-y-auto text-xs">
                {alarms.map((a) => (
                  <div key={a.id} className="p-2 rounded border" style={{ borderColor: "var(--border-subtle)" }}>
                    <StatusBadge label={`${a.code} (${a.status})`} tone={a.status === "active" ? "crit" : "ok"} />
                    <div className="mt-1">{a.message}</div>
                  </div>
                ))}
              </div>
              <div className="pt-2 border-t text-[11px] font-mono max-h-40 overflow-y-auto space-y-1" style={{ borderColor: "var(--border-subtle)" }}>
                {telemetry.slice(0, 12).map((t) => (
                  <div key={t.id} className="flex justify-between">
                    <span>{t.metric_name}</span>
                    <span className="text-cyan-400">
                      {t.value} ({t.is_simulated ? "SIM" : "HW"})
                    </span>
                  </div>
                ))}
              </div>
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}

export function DeviceInventoryView({ project }: { project: any }) {
  const [devices, setDevices] = useState<any[]>([]);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [agents, setAgents] = useState<any[]>([]);
  const [name, setName] = useState("External Sensor RTU-09");
  const [sourceMode, setSourceMode] = useState("simulated");
  const [protocol, setProtocol] = useState("modbus_tcp");
  const [host, setHost] = useState("127.0.0.1");
  const [port, setPort] = useState(15155);
  const [edgeAgentId, setEdgeAgentId] = useState("");
  const [selectedDev, setSelectedDev] = useState<any>(null);
  const [writeAddr, setWriteAddr] = useState(0);
  const [writeVal, setWriteVal] = useState(50);
  const [adapterOutput, setAdapterOutput] = useState<any>(null);

  async function load() {
    if (!project) return;
    const [dl, ap, ag] = await Promise.all([
      apiFetch(`/projects/${project.id}/devices`),
      apiFetch(`/projects/${project.id}/write-approvals`),
      apiFetch(`/projects/${project.id}/edge-agents`),
    ]);
    setDevices(dl);
    setApprovals(ap);
    setAgents(ag);
    if (ag.length && !edgeAgentId) setEdgeAgentId(ag[0].id);
  }

  useEffect(() => {
    load();
  }, [project?.id]);

  if (!project) return <Panel title="Device Inventory">Select or create a project first.</Panel>;

  async function createDevice(e: React.FormEvent) {
    e.preventDefault();
    const res = await apiFetch(`/projects/${project.id}/devices`, {
      method: "POST",
      body: JSON.stringify({
        name,
        source_mode: sourceMode,
        protocol,
        host,
        port: Number(port),
        edge_agent_id: sourceMode === "physical_edge" ? edgeAgentId : null,
        write_allowlist: [0, 1],
        operating_limits: { min: 0, max: 1000 },
      }),
    });
    setSelectedDev(res);
    await load();
  }

  async function adapterRead(devId: string) {
    const res = await apiFetch(`/devices/${devId}/adapter/read`, {
      method: "POST",
      body: JSON.stringify({ register_type: "holding_register", address: 0, count: 4 }),
    });
    setAdapterOutput(res);
  }

  async function requestPhysicalOrSimWrite(devId: string) {
    try {
      const res = await apiFetch(`/devices/${devId}/adapter/write`, {
        method: "POST",
        body: JSON.stringify({
          register_type: "holding_register",
          address: Number(writeAddr),
          value: Number(writeVal),
          reason: "Operator inventory command",
        }),
      });
      setAdapterOutput(res);
      await load();
    } catch (e: any) {
      setAdapterOutput({ error: e.message });
    }
  }

  async function togglePhysicalWritePolicy(dev: any) {
    await apiFetch(`/devices/${dev.id}/safety`, {
      method: "PATCH",
      body: JSON.stringify({
        allow_physical_write: !dev.allow_physical_write,
        write_allowlist: dev.write_allowlist?.length ? dev.write_allowlist : [0, 1],
        operating_limits: dev.operating_limits || { min: 0, max: 1000 },
      }),
    });
    await load();
  }

  async function decideApproval(id: string, decision: "approve" | "reject") {
    await apiFetch(`/write-approvals/${id}/${decision}`, { method: "POST" });
    await load();
  }

  return (
    <div className="space-y-4">
      <Panel title={`Device Inventory & Hardware Safety Controls — ${project.name}`}>
        <form onSubmit={createDevice} className="grid grid-cols-1 md:grid-cols-6 gap-2 text-xs mb-4">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Device Name"
            className="px-2.5 py-1.5 rounded border"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            required
          />
          <select
            value={sourceMode}
            onChange={(e) => setSourceMode(e.target.value)}
            className="px-2.5 py-1.5 rounded border"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
          >
            <option value="simulated">Simulated Device</option>
            <option value="physical_edge">Physical (Via Edge Agent)</option>
          </select>
          <select
            value={protocol}
            onChange={(e) => setProtocol(e.target.value)}
            className="px-2.5 py-1.5 rounded border"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
          >
            <option value="modbus_tcp">Modbus TCP</option>
            <option value="modbus_rtu">Modbus RTU / RS-485</option>
          </select>
          <input
            value={host}
            onChange={(e) => setHost(e.target.value)}
            placeholder="Host IP"
            className="px-2.5 py-1.5 rounded border font-mono"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
          />
          {sourceMode === "physical_edge" ? (
            <select
              value={edgeAgentId}
              onChange={(e) => setEdgeAgentId(e.target.value)}
              className="px-2.5 py-1.5 rounded border font-mono"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              <option value="">Select Edge Agent</option>
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          ) : (
            <input
              type="number"
              value={port}
              onChange={(e) => setPort(Number(e.target.value))}
              className="px-2.5 py-1.5 rounded border font-mono"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
          )}
          <ActionButton type="submit">+ Register Device</ActionButton>
        </form>

        <div className="space-y-2">
          {devices.map((d) => (
            <div
              key={d.id}
              onClick={() => setSelectedDev(d)}
              className="p-3 rounded border flex flex-wrap items-center justify-between gap-2 text-xs cursor-pointer"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              <div>
                <div className="font-semibold flex items-center gap-2">
                  <span>{d.name}</span>
                  <StatusBadge
                    label={d.is_simulated ? "SIMULATED" : "PHYSICAL HARDWARE"}
                    tone={d.is_simulated ? "info" : "warn"}
                  />
                  <StatusBadge
                    label={d.status}
                    tone={d.status.includes("running") || d.status === "physical_connected" ? "ok" : d.status === "faulted" ? "crit" : "neutral"}
                  />
                </div>
                <div className="font-mono opacity-80 mt-0.5">
                  {d.protocol} • {d.host}:{d.port} • Unit {d.unit_id} • Physical Write:{" "}
                  {d.allow_physical_write ? "AUTHORIZED" : "READ-ONLY LOCKED"}
                </div>
              </div>

              <div className="flex flex-wrap gap-1.5">
                <ActionButton onClick={() => adapterRead(d.id)} variant="secondary">
                  Adapter Read
                </ActionButton>
                <ActionButton onClick={() => requestPhysicalOrSimWrite(d.id)} variant="primary">
                  Adapter Write ({writeVal}@{writeAddr})
                </ActionButton>
                {!d.is_simulated && (
                  <ActionButton onClick={() => togglePhysicalWritePolicy(d)} variant="danger">
                    {d.allow_physical_write ? "Lock Read-Only" : "Authorize Physical Write"}
                  </ActionButton>
                )}
              </div>
            </div>
          ))}
        </div>
        {adapterOutput && (
          <pre className="mt-3 p-2.5 rounded bg-[#060a10] text-cyan-300 text-xs font-mono">
            {JSON.stringify(adapterOutput, null, 2)}
          </pre>
        )}
      </Panel>

      <Panel title="Physical Equipment Write Approval Queue (Human-in-the-Loop Gate)">
        <div className="flex gap-2 mb-3 text-xs">
          <input
            type="number"
            value={writeAddr}
            onChange={(e) => setWriteAddr(Number(e.target.value))}
            placeholder="Reg Addr"
            className="w-24 px-2 py-1 rounded border font-mono"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
          />
          <input
            type="number"
            value={writeVal}
            onChange={(e) => setWriteVal(Number(e.target.value))}
            placeholder="Target Value"
            className="w-28 px-2 py-1 rounded border font-mono"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
          />
        </div>
        <div className="space-y-2 text-xs">
          {approvals.map((a) => (
            <div key={a.id} className="p-2.5 rounded border flex items-center justify-between" style={{ borderColor: "var(--border-subtle)" }}>
              <div className="font-mono">
                FC{a.function_code} Addr {a.register_address} → {a.target_value} | {a.reason} |{" "}
                <StatusBadge label={a.status} tone={a.status === "pending" ? "warn" : "ok"} />
              </div>
              {a.status === "pending" && (
                <div className="flex gap-1.5">
                  <ActionButton onClick={() => decideApproval(a.id, "approve")} variant="success">
                    Approve & Dispatch
                  </ActionButton>
                  <ActionButton onClick={() => decideApproval(a.id, "reject")} variant="danger">
                    Reject
                  </ActionButton>
                </div>
              )}
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}
