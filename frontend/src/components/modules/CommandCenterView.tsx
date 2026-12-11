"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { ActionButton, KpiTile, Panel, StatusBadge } from "@/components/ui/Primitives";

export function CommandCenterView({
  orgId,
  onSelectProject,
  onNavigate,
}: {
  orgId: string;
  onSelectProject: (project: any) => void;
  onNavigate: (tab: string) => void;
}) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");

  async function refresh() {
    setLoading(true);
    setErr("");
    try {
      const res = await apiFetch(`/command-center/overview${orgId ? `?org_id=${orgId}` : ""}`);
      setData(res);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, [orgId]);

  if (loading && !data) return <div className="p-6 text-xs font-mono">Loading live platform telemetry...</div>;
  if (err) return <div className="p-6 text-rose-400 text-xs">{err}</div>;

  const c = data?.counts || {};

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold">Engineering Command Center</h2>
          <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
            Live operational posture across projects, execution sandboxes, industrial networks, Modbus buses, and team delivery.
          </p>
        </div>
        <ActionButton onClick={refresh} variant="secondary">
          Refresh Telemetry
        </ActionButton>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-6 gap-3">
        <KpiTile label="Projects" value={c.projects ?? 0} sub="Active engineering workspaces" tone="info" />
        <KpiTile
          label="Linux & Python"
          value={`${c.linux_workspaces_running ?? 0}/${c.linux_workspaces_total ?? 0}`}
          sub={`${c.python_workspaces ?? 0} Python studios`}
          tone="ok"
        />
        <KpiTile
          label="Virtual Factories"
          value={`${c.factories_running ?? 0}/${c.factories_total ?? 0}`}
          sub={`${c.network_topologies ?? 0} topologies`}
          tone={c.factories_running > 0 ? "ok" : "info"}
        />
        <KpiTile
          label="Devices Online"
          value={`${c.devices_online ?? 0}/${c.devices_total ?? 0}`}
          sub={`${c.devices_faulted ?? 0} faulted`}
          tone={c.devices_faulted > 0 ? "crit" : "ok"}
        />
        <KpiTile
          label="Modbus Traffic"
          value={c.modbus_frames_total ?? 0}
          sub={`${c.modbus_errors ?? 0} protocol errors`}
          tone={c.modbus_errors > 0 ? "warn" : "info"}
        />
        <KpiTile
          label="Tasks & Edge"
          value={`${c.tasks_done ?? 0}/${c.tasks_total ?? 0}`}
          sub={`${c.edge_agents_online ?? 0}/${c.edge_agents_total ?? 0} edge online`}
          tone="ok"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Panel
          title="Engineering Projects"
          subtitle="Click any project to focus all studio modules"
          className="lg:col-span-2"
          actions={
            <ActionButton onClick={() => onNavigate("projects")} variant="primary">
              Manage Projects
            </ActionButton>
          }
        >
          {data?.projects?.length === 0 ? (
            <div className="text-xs py-6 text-center" style={{ color: "var(--text-secondary)" }}>
              No engineering projects yet. Create your first project in the Projects module.
            </div>
          ) : (
            <div className="space-y-2">
              {data?.projects?.map((p: any) => (
                <div
                  key={p.id}
                  onClick={() => onSelectProject(p)}
                  className="flex items-center justify-between p-3 rounded border cursor-pointer hover:border-cyan-500/60 transition-colors"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                >
                  <div>
                    <div className="font-medium text-sm">{p.name}</div>
                    <div className="text-[11px] font-mono" style={{ color: "var(--text-secondary)" }}>
                      ID: {p.id.slice(0, 8)} • Updated {new Date(p.updated_at).toLocaleString()}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge label={p.environment_mode} tone={p.environment_mode === "hybrid" ? "warn" : "info"} />
                    <StatusBadge label={p.status} tone="ok" />
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>

        <Panel title="Active Operational Alarms" subtitle="Real-time process & communication alerts">
          {data?.active_alarms?.length === 0 ? (
            <div className="text-xs py-6 text-center text-emerald-400 font-mono">ALL SYSTEMS NOMINAL</div>
          ) : (
            <div className="space-y-2 max-h-72 overflow-y-auto">
              {data?.active_alarms?.map((a: any) => (
                <div
                  key={a.id}
                  className="p-2.5 rounded border text-xs"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                >
                  <div className="flex items-center justify-between mb-1">
                    <StatusBadge label={a.code} tone={a.severity === "critical" ? "crit" : "warn"} />
                    <StatusBadge label={a.is_simulated ? "SIMULATED" : "HARDWARE"} tone="neutral" />
                  </div>
                  <div>{a.message}</div>
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>

      <Panel title="Recent Automated Test Executions">
        {data?.recent_test_runs?.length === 0 ? (
          <div className="text-xs py-4" style={{ color: "var(--text-secondary)" }}>
            No recorded test suites yet. Run pytest in Python Studio or record test runs from Architecture/Tasks.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left border-b" style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}>
                  <th className="py-2 pr-3">Suite</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Passed / Total</th>
                  <th className="py-2 pr-3">Duration</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {data?.recent_test_runs?.map((tr: any) => (
                  <tr key={tr.id} className="border-b" style={{ borderColor: "var(--border-subtle)" }}>
                    <td className="py-2 pr-3 font-mono">{tr.suite_name}</td>
                    <td className="py-2 pr-3">{tr.test_type}</td>
                    <td className="py-2 pr-3 font-mono">
                      {tr.passed_tests}/{tr.total_tests}
                    </td>
                    <td className="py-2 pr-3 font-mono">{tr.duration_ms} ms</td>
                    <td className="py-2">
                      <StatusBadge label={tr.status} tone={tr.status === "passed" ? "ok" : "crit"} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}

export function ProjectsView({
  orgId,
  selectedProject,
  onSelectProject,
}: {
  orgId: string;
  selectedProject: any;
  onSelectProject: (p: any) => void;
}) {
  const [projects, setProjects] = useState<any[]>([]);
  const [requirements, setRequirements] = useState<any[]>([]);
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [mode, setMode] = useState("simulation");
  const [reqCode, setReqCode] = useState("REQ-001");
  const [reqTitle, setReqTitle] = useState("");
  const [reqDesc, setReqDesc] = useState("");
  const [reqCriteria, setReqCriteria] = useState("");
  const [msg, setMsg] = useState("");

  async function load() {
    const list = await apiFetch(`/projects${orgId ? `?org_id=${orgId}` : ""}`);
    setProjects(list);
    if (selectedProject) {
      const reqs = await apiFetch(`/projects/${selectedProject.id}/requirements`);
      setRequirements(reqs);
    }
  }

  useEffect(() => {
    load();
  }, [orgId, selectedProject?.id]);

  async function createProject(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim() || !orgId) return;
    const created = await apiFetch("/projects", {
      method: "POST",
      body: JSON.stringify({ org_id: orgId, name, description: desc, environment_mode: mode }),
    });
    setName("");
    setDesc("");
    onSelectProject(created);
    setMsg(`Created project ${created.name}`);
    await load();
  }

  async function addRequirement(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedProject || !reqTitle.trim()) return;
    await apiFetch(`/projects/${selectedProject.id}/requirements`, {
      method: "POST",
      body: JSON.stringify({
        code: reqCode,
        title: reqTitle,
        description: reqDesc,
        acceptance_criteria: reqCriteria,
      }),
    });
    setReqTitle("");
    setReqDesc("");
    setReqCriteria("");
    setMsg(`Added requirement ${reqCode}`);
    await load();
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Engineering Projects & Requirements</h2>
        {msg && <StatusBadge label={msg} tone="ok" />}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Panel title="Create Engineering Project">
          <form onSubmit={createProject} className="space-y-3 text-xs">
            <div>
              <label className="block mb-1 font-medium">Project Name</label>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Municipal Water Station OT Modernization"
                className="w-full px-3 py-2 rounded border"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                required
              />
            </div>
            <div>
              <label className="block mb-1 font-medium">Description</label>
              <textarea
                value={desc}
                onChange={(e) => setDesc(e.target.value)}
                rows={2}
                placeholder="Scope, PLCs, Modbus topology & software objectives"
                className="w-full px-3 py-2 rounded border"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
            </div>
            <div>
              <label className="block mb-1 font-medium">Environment Mode</label>
              <select
                value={mode}
                onChange={(e) => setMode(e.target.value)}
                className="w-full px-3 py-2 rounded border"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              >
                <option value="simulation">Simulation First (Default Safe)</option>
                <option value="hybrid">Hybrid (Simulation + Edge Gateway)</option>
              </select>
            </div>
            <ActionButton type="submit" variant="primary">
              Create Project
            </ActionButton>
          </form>
        </Panel>

        <Panel title="Project Directory" subtitle="Select active project context">
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {projects.map((p) => (
              <div
                key={p.id}
                onClick={() => onSelectProject(p)}
                className={`p-3 rounded border cursor-pointer flex items-center justify-between ${
                  selectedProject?.id === p.id ? "ring-1 ring-cyan-500" : ""
                }`}
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              >
                <div>
                  <div className="text-sm font-medium">{p.name}</div>
                  <div className="text-xs opacity-75">{p.description || "No description"}</div>
                </div>
                <StatusBadge label={selectedProject?.id === p.id ? "ACTIVE" : p.environment_mode} tone={selectedProject?.id === p.id ? "ok" : "info"} />
              </div>
            ))}
          </div>
        </Panel>
      </div>

      {selectedProject && (
        <Panel title={`Requirements Registry — ${selectedProject.name}`}>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <form onSubmit={addRequirement} className="space-y-2.5 text-xs">
              <input
                value={reqCode}
                onChange={(e) => setReqCode(e.target.value)}
                placeholder="Code (e.g. REQ-001)"
                className="w-full px-2.5 py-1.5 rounded border font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                required
              />
              <input
                value={reqTitle}
                onChange={(e) => setReqTitle(e.target.value)}
                placeholder="Requirement title"
                className="w-full px-2.5 py-1.5 rounded border"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                required
              />
              <textarea
                value={reqDesc}
                onChange={(e) => setReqDesc(e.target.value)}
                placeholder="Technical requirement details"
                rows={2}
                className="w-full px-2.5 py-1.5 rounded border"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
              <input
                value={reqCriteria}
                onChange={(e) => setReqCriteria(e.target.value)}
                placeholder="Acceptance criteria"
                className="w-full px-2.5 py-1.5 rounded border"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
              <ActionButton type="submit">Add Requirement</ActionButton>
            </form>

            <div className="lg:col-span-2 space-y-2 max-h-64 overflow-y-auto">
              {requirements.map((r) => (
                <div
                  key={r.id}
                  className="p-2.5 rounded border text-xs"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-mono font-semibold text-cyan-400">
                      {r.code} — {r.title}
                    </span>
                    <StatusBadge label={r.status} tone="ok" />
                  </div>
                  <div style={{ color: "var(--text-secondary)" }}>{r.description}</div>
                  {r.acceptance_criteria && (
                    <div className="mt-1 font-mono text-[11px] opacity-80">AC: {r.acceptance_criteria}</div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </Panel>
      )}
    </div>
  );
}
