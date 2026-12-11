"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { ActionButton, Panel, StatusBadge } from "@/components/ui/Primitives";
import { CodeEditorPane } from "@/components/CodeEditorPane";
import { TerminalPane } from "@/components/TerminalPane";

export function PythonStudioView({ project, theme }: { project: any; theme: "dark" | "light" }) {
  const [workspaces, setWorkspaces] = useState<any[]>([]);
  const [activeWs, setActiveWs] = useState<any>(null);
  const [files, setFiles] = useState<any[]>([]);
  const [activeFile, setActiveFile] = useState("src/client.py");
  const [code, setCode] = useState("");
  const [devices, setDevices] = useState<any[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState("");
  const [runResult, setRunResult] = useState<any>(null);
  const [gitInfo, setGitInfo] = useState<any>(null);
  const [newWsName, setNewWsName] = useState("plc-telemetry-app");
  const [template, setTemplate] = useState("modbus_client");
  const [commitMsg, setCommitMsg] = useState("feat: update modbus telemetry client");
  const [branchName, setBranchName] = useState("feature/modbus-poller");
  const [pipPkg, setPipPkg] = useState("");
  const [newFilePath, setNewFilePath] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadWorkspaces() {
    if (!project) return;
    const [wsList, devs] = await Promise.all([
      apiFetch(`/projects/${project.id}/python-workspaces`),
      apiFetch(`/projects/${project.id}/devices`),
    ]);
    setWorkspaces(wsList);
    setDevices(devs);
    if (devs.length && !selectedDeviceId) {
      const tcpDev = devs.find((d: any) => d.protocol === "modbus_tcp");
      setSelectedDeviceId((tcpDev || devs[0]).id);
    }
    if (wsList.length && !activeWs) {
      selectWorkspace(wsList[0]);
    }
  }

  async function selectWorkspace(ws: any) {
    setActiveWs(ws);
    const [fl, gi] = await Promise.all([
      apiFetch(`/python-workspaces/${ws.id}/files`),
      apiFetch(`/python-workspaces/${ws.id}/git`),
    ]);
    setFiles(fl.filter((f: any) => !f.is_dir));
    setGitInfo(gi);
    const firstPy = fl.find((f: any) => !f.is_dir && f.path.endsWith(".py"))?.path || fl[0]?.path;
    if (firstPy) openFile(ws.id, firstPy);
  }

  async function openFile(wsId: string, path: string) {
    setActiveFile(path);
    const res = await apiFetch(`/python-workspaces/${wsId}/file?path=${encodeURIComponent(path)}`);
    setCode(res.content);
  }

  useEffect(() => {
    loadWorkspaces();
  }, [project?.id]);

  if (!project) {
    return <Panel title="Python Development Studio">Select or create a project first.</Panel>;
  }

  async function createWorkspace() {
    setBusy(true);
    try {
      const created = await apiFetch(`/projects/${project.id}/python-workspaces`, {
        method: "POST",
        body: JSON.stringify({ name: newWsName, template, network_policy: "project_sim" }),
      });
      await loadWorkspaces();
      selectWorkspace(created);
    } finally {
      setBusy(false);
    }
  }

  async function saveCurrentFile() {
    if (!activeWs) return;
    await apiFetch(`/python-workspaces/${activeWs.id}/file`, {
      method: "PUT",
      body: JSON.stringify({ path: activeFile, content: code }),
    });
    const fl = await apiFetch(`/python-workspaces/${activeWs.id}/files`);
    setFiles(fl.filter((f: any) => !f.is_dir));
  }

  async function createNewFile() {
    if (!activeWs || !newFilePath.trim()) return;
    await apiFetch(`/python-workspaces/${activeWs.id}/file`, {
      method: "PUT",
      body: JSON.stringify({ path: newFilePath.trim(), content: "# New Python module\n" }),
    });
    const p = newFilePath.trim();
    setNewFilePath("");
    const fl = await apiFetch(`/python-workspaces/${activeWs.id}/files`);
    setFiles(fl.filter((f: any) => !f.is_dir));
    openFile(activeWs.id, p);
  }

  async function runCode(mode: "run" | "pytest" | "debug_trace" | "pip_install") {
    if (!activeWs) return;
    setBusy(true);
    try {
      await saveCurrentFile();
      const res = await apiFetch(`/python-workspaces/${activeWs.id}/execute`, {
        method: "POST",
        body: JSON.stringify({
          entrypoint: activeFile,
          mode,
          packages: mode === "pip_install" ? pipPkg.split(/\s+/).filter(Boolean) : [],
          device_id: selectedDeviceId || null,
        }),
      });
      setRunResult(res);
      if (mode === "pip_install") setPipPkg("");
    } finally {
      setBusy(false);
    }
  }

  async function commitGit() {
    if (!activeWs) return;
    await saveCurrentFile();
    const res = await apiFetch(`/python-workspaces/${activeWs.id}/git/commit`, {
      method: "POST",
      body: JSON.stringify({ message: commitMsg }),
    });
    setGitInfo(res.git);
  }

  async function switchBranch() {
    if (!activeWs || !branchName.trim()) return;
    const res = await apiFetch(`/python-workspaces/${activeWs.id}/git/branch`, {
      method: "POST",
      body: JSON.stringify({ branch_name: branchName.trim() }),
    });
    setGitInfo(res.git);
  }

  return (
    <div className="space-y-4">
      <Panel
        title={`Python Development Studio — ${project.name}`}
        subtitle="Isolated non-root container execution with real Modbus network bridge & Dulwich Git"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <input
              value={newWsName}
              onChange={(e) => setNewWsName(e.target.value)}
              className="px-2 py-1 rounded border text-xs"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
            <select
              value={template}
              onChange={(e) => setTemplate(e.target.value)}
              className="px-2 py-1 rounded border text-xs"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              <option value="modbus_client">Modbus TCP Client</option>
              <option value="modbus_rtu_poller">Modbus RTU Poller</option>
              <option value="fastapi_telemetry_api">FastAPI Telemetry API</option>
            </select>
            <ActionButton onClick={createWorkspace} disabled={busy}>
              + New Workspace
            </ActionButton>
          </div>
        }
      >
        <div className="flex flex-wrap gap-2">
          {workspaces.map((w) => (
            <button
              key={w.id}
              onClick={() => selectWorkspace(w)}
              className={`px-3 py-1.5 rounded border text-xs font-mono cursor-pointer ${
                activeWs?.id === w.id ? "border-cyan-500 bg-cyan-500/15" : ""
              }`}
              style={{ borderColor: activeWs?.id === w.id ? undefined : "var(--border-subtle)" }}
            >
              {w.name} ({w.current_branch})
            </button>
          ))}
        </div>
      </Panel>

      {activeWs && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <Panel title="Project Files & Git" className="lg:col-span-3 space-y-3">
            <div className="flex gap-1">
              <input
                value={newFilePath}
                onChange={(e) => setNewFilePath(e.target.value)}
                placeholder="src/new_mod.py"
                className="w-full px-2 py-1 rounded border text-xs font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
              <ActionButton onClick={createNewFile} variant="secondary">
                Add
              </ActionButton>
            </div>
            <div className="space-y-1 max-h-56 overflow-y-auto">
              {files.map((f) => (
                <button
                  key={f.path}
                  onClick={() => openFile(activeWs.id, f.path)}
                  className={`w-full text-left px-2 py-1 rounded text-xs font-mono cursor-pointer ${
                    activeFile === f.path ? "bg-cyan-600/20 text-cyan-300" : "hover:bg-slate-800/40"
                  }`}
                >
                  {f.path}
                </button>
              ))}
            </div>

            <div className="pt-3 border-t space-y-2 text-xs" style={{ borderColor: "var(--border-subtle)" }}>
              <div className="font-semibold">Git ({gitInfo?.branch || "main"})</div>
              <div className="flex gap-1">
                <input
                  value={branchName}
                  onChange={(e) => setBranchName(e.target.value)}
                  className="w-full px-2 py-1 rounded border font-mono"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
                <ActionButton onClick={switchBranch} variant="secondary">
                  Branch
                </ActionButton>
              </div>
              <div className="flex gap-1">
                <input
                  value={commitMsg}
                  onChange={(e) => setCommitMsg(e.target.value)}
                  className="w-full px-2 py-1 rounded border"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
                <ActionButton onClick={commitGit}>Commit</ActionButton>
              </div>
              <div className="space-y-1 max-h-28 overflow-y-auto font-mono text-[11px] opacity-80">
                {gitInfo?.commits?.map((c: any) => (
                  <div key={c.sha}>
                    {c.sha} — {c.message}
                  </div>
                ))}
              </div>
            </div>
          </Panel>

          <Panel
            title={`Editor: ${activeFile}`}
            className="lg:col-span-9 space-y-3"
            actions={
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={selectedDeviceId}
                  onChange={(e) => setSelectedDeviceId(e.target.value)}
                  className="px-2 py-1 rounded border text-xs font-mono"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                >
                  <option value="">No Target Device Env</option>
                  {devices.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name} ({d.protocol} :{d.port})
                    </option>
                  ))}
                </select>
                <ActionButton onClick={saveCurrentFile} variant="secondary">
                  Save
                </ActionButton>
                <ActionButton onClick={() => runCode("run")} variant="success" disabled={busy}>
                  Run Script
                </ActionButton>
                <ActionButton onClick={() => runCode("debug_trace")} variant="secondary" disabled={busy}>
                  Debug Trace
                </ActionButton>
                <ActionButton onClick={() => runCode("pytest")} variant="primary" disabled={busy}>
                  Run Pytest
                </ActionButton>
              </div>
            }
          >
            <CodeEditorPane
              value={code}
              onChange={setCode}
              language={activeFile.endsWith(".py") ? "python" : activeFile.endsWith(".md") ? "markdown" : "plaintext"}
              theme={theme === "dark" ? "vs-dark" : "light"}
              height="360px"
            />

            <div className="flex items-center gap-2 text-xs">
              <input
                value={pipPkg}
                onChange={(e) => setPipPkg(e.target.value)}
                placeholder="Install PyPI packages into isolated workspace (e.g. numpy structlog)"
                className="flex-1 px-2.5 py-1.5 rounded border font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
              <ActionButton onClick={() => runCode("pip_install")} variant="secondary" disabled={busy}>
                Install Package
              </ActionButton>
            </div>

            {runResult && (
              <div
                className="rounded border p-3 font-mono text-xs space-y-1"
                style={{ backgroundColor: "#060a10", borderColor: "var(--border-subtle)", color: "#e2e8f0" }}
              >
                <div className="flex items-center justify-between">
                  <StatusBadge
                    label={`EXIT ${runResult.exit_code}`}
                    tone={runResult.exit_code === 0 ? "ok" : "crit"}
                  />
                  <span className="text-[11px] opacity-70">
                    {runResult.isolation_mode} • {runResult.duration_ms} ms
                  </span>
                </div>
                {runResult.stdout && <pre className="whitespace-pre-wrap text-emerald-300">{runResult.stdout}</pre>}
                {runResult.stderr && <pre className="whitespace-pre-wrap text-rose-400">{runResult.stderr}</pre>}
              </div>
            )}
          </Panel>
        </div>
      )}
    </div>
  );
}

export function LinuxLabView({ project }: { project: any }) {
  const [workspaces, setWorkspaces] = useState<any[]>([]);
  const [activeWs, setActiveWs] = useState<any>(null);
  const [labs, setLabs] = useState<any[]>([]);
  const [wsName, setWsName] = useState("ot-ubuntu-lab");
  const [command, setCommand] = useState("uname -a && ip -br addr && python3 -c 'import pymodbus; print(pymodbus.__version__)'");
  const [execOut, setExecOut] = useState<any>(null);
  const [inspectOut, setInspectOut] = useState("");
  const [snapLabel, setSnapLabel] = useState("baseline-configured");
  const [labResult, setLabResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    if (!project) return;
    const [wsList, labList] = await Promise.all([
      apiFetch(`/projects/${project.id}/linux-workspaces`),
      apiFetch("/linux/labs"),
    ]);
    setWorkspaces(wsList);
    setLabs(labList);
    if (wsList.length && !activeWs) setActiveWs(wsList[0]);
  }

  useEffect(() => {
    load();
  }, [project?.id]);

  if (!project) return <Panel title="Linux Laboratory">Select or create a project first.</Panel>;

  async function createLab() {
    setBusy(true);
    try {
      const created = await apiFetch(`/projects/${project.id}/linux-workspaces`, {
        method: "POST",
        body: JSON.stringify({ name: wsName }),
      });
      await load();
      setActiveWs(created);
    } finally {
      setBusy(false);
    }
  }

  async function doLifecycle(action: string) {
    if (!activeWs) return;
    setBusy(true);
    try {
      const res = await apiFetch(`/linux-workspaces/${activeWs.id}/lifecycle/${action}`, { method: "POST" });
      if (action === "remove") setActiveWs(null);
      else setActiveWs({ ...activeWs, status: res.status });
      await load();
    } finally {
      setBusy(false);
    }
  }

  async function runCmd() {
    if (!activeWs) return;
    const res = await apiFetch(`/linux-workspaces/${activeWs.id}/exec`, {
      method: "POST",
      body: JSON.stringify({ command }),
    });
    setExecOut(res);
  }

  async function inspectSys() {
    if (!activeWs) return;
    const res = await apiFetch(`/linux-workspaces/${activeWs.id}/inspect`);
    setInspectOut(res.raw_telemetry);
  }

  async function takeSnapshot() {
    if (!activeWs) return;
    const res = await apiFetch(`/linux-workspaces/${activeWs.id}/snapshot`, {
      method: "POST",
      body: JSON.stringify({ label: snapLabel }),
    });
    setActiveWs({ ...activeWs, snapshots: res.snapshots });
  }

  async function verifyLab(labId: string) {
    if (!activeWs) return;
    const res = await apiFetch(`/linux-workspaces/${activeWs.id}/labs/${labId}/verify`, { method: "POST" });
    setLabResult(res);
  }

  return (
    <div className="space-y-4">
      <Panel
        title={`Professional Ubuntu 24.04 Linux Laboratory — ${project.name}`}
        subtitle="Genuine isolated Linux containers with interactive PTY terminal, snapshots, and guided OT/admin exercises"
        actions={
          <div className="flex items-center gap-2">
            <input
              value={wsName}
              onChange={(e) => setWsName(e.target.value)}
              className="px-2.5 py-1 rounded border text-xs font-mono"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
            <ActionButton onClick={createLab} disabled={busy}>
              + Launch Ubuntu Container
            </ActionButton>
          </div>
        }
      >
        <div className="flex flex-wrap gap-2">
          {workspaces.map((w) => (
            <button
              key={w.id}
              onClick={() => setActiveWs(w)}
              className={`px-3 py-1.5 rounded border text-xs font-mono cursor-pointer flex items-center gap-2 ${
                activeWs?.id === w.id ? "border-cyan-500 bg-cyan-500/15" : ""
              }`}
              style={{ borderColor: activeWs?.id === w.id ? undefined : "var(--border-subtle)" }}
            >
              <span>{w.name}</span>
              <StatusBadge label={w.status} tone={w.status === "running" ? "ok" : "warn"} />
            </button>
          ))}
        </div>
      </Panel>

      {activeWs && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-8 space-y-4">
            <Panel
              title={`Interactive Terminal: ${activeWs.container_name}`}
              actions={
                <div className="flex flex-wrap gap-1.5">
                  <ActionButton onClick={() => doLifecycle("start")} variant="success" disabled={busy}>
                    Start
                  </ActionButton>
                  <ActionButton onClick={() => doLifecycle("restart")} variant="secondary" disabled={busy}>
                    Restart
                  </ActionButton>
                  <ActionButton onClick={() => doLifecycle("stop")} variant="secondary" disabled={busy}>
                    Stop
                  </ActionButton>
                  <ActionButton onClick={inspectSys} variant="primary">
                    Inspect OS
                  </ActionButton>
                  <ActionButton onClick={() => doLifecycle("remove")} variant="danger" disabled={busy}>
                    Remove
                  </ActionButton>
                </div>
              }
            >
              {activeWs.status === "running" ? (
                <TerminalPane key={activeWs.id} workspaceId={activeWs.id} />
              ) : (
                <div className="p-6 text-center text-xs font-mono opacity-75">
                  Container is stopped. Click Start to attach PTY terminal.
                </div>
              )}

              <div className="mt-3 flex gap-2">
                <input
                  value={command}
                  onChange={(e) => setCommand(e.target.value)}
                  className="flex-1 px-3 py-1.5 rounded border text-xs font-mono"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
                <ActionButton onClick={runCmd}>Exec Command</ActionButton>
              </div>
              {execOut && (
                <pre className="mt-2 p-2.5 rounded bg-[#060a10] text-emerald-300 text-xs font-mono whitespace-pre-wrap">
                  {execOut.stdout || execOut.stderr || `Exit ${execOut.exit_code}`}
                </pre>
              )}
              {inspectOut && (
                <pre className="mt-2 p-2.5 rounded bg-[#060a10] text-cyan-300 text-xs font-mono whitespace-pre-wrap">
                  {inspectOut}
                </pre>
              )}
            </Panel>
          </div>

          <div className="lg:col-span-4 space-y-4">
            <Panel title="Snapshots">
              <div className="flex gap-2 mb-2">
                <input
                  value={snapLabel}
                  onChange={(e) => setSnapLabel(e.target.value)}
                  className="flex-1 px-2 py-1 rounded border text-xs font-mono"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
                <ActionButton onClick={takeSnapshot}>Snapshot</ActionButton>
              </div>
              <div className="space-y-1 text-xs font-mono">
                {(activeWs.snapshots || []).map((s: any, idx: number) => (
                  <div key={idx} className="p-2 rounded border" style={{ borderColor: "var(--border-subtle)" }}>
                    {s.image_ref}
                  </div>
                ))}
              </div>
            </Panel>

            <Panel title="Practical Linux Labs">
              <div className="space-y-2.5 max-h-96 overflow-y-auto">
                {labs.map((lab) => (
                  <div
                    key={lab.id}
                    className="p-2.5 rounded border text-xs space-y-1.5"
                    style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{lab.title}</span>
                      <StatusBadge label={lab.difficulty} tone="info" />
                    </div>
                    <ul className="list-disc pl-4 space-y-0.5 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                      {lab.objectives.map((o: string, i: number) => (
                        <li key={i}>{o}</li>
                      ))}
                    </ul>
                    <ActionButton onClick={() => verifyLab(lab.id)} variant="secondary">
                      Verify Lab Completion
                    </ActionButton>
                  </div>
                ))}
              </div>
              {labResult && (
                <div className="mt-2 p-2 rounded border text-xs font-mono" style={{ borderColor: "var(--border-subtle)" }}>
                  <StatusBadge label={labResult.passed ? "LAB PASSED" : "NOT YET COMPLETE"} tone={labResult.passed ? "ok" : "warn"} />
                  <div className="mt-1">{labResult.stdout || labResult.stderr}</div>
                </div>
              )}
            </Panel>
          </div>
        </div>
      )}
    </div>
  );
}
