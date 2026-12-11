"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { ActionButton, Panel, StatusBadge } from "@/components/ui/Primitives";
import { FlowCanvas } from "@/components/FlowCanvas";
import type { Edge, Node } from "@xyflow/react";

export function ArchitectureDesignerView({ project }: { project: any }) {
  const [diagrams, setDiagrams] = useState<any[]>([]);
  const [adrs, setAdrs] = useState<any[]>([]);
  const [activeDiag, setActiveDiag] = useState<any>(null);
  const [diagName, setDiagName] = useState("ForgeOT SCADA & Control C4 Container");
  const [diagType, setDiagType] = useState("c4_container");
  const [adrNum, setAdrNum] = useState("ADR-101");
  const [adrTitle, setAdrTitle] = useState("Use Async PyModbus Adapter Boundary");
  const [adrProblem, setAdrProblem] = useState("Decouple industrial PLC polling from simulation vs edge drivers.");
  const [adrSolution, setAdrSolution] = useState("Define an abstract DeviceAdapter interface shared by control services.");

  async function load() {
    if (!project) return;
    const [dlist, alist] = await Promise.all([
      apiFetch(`/projects/${project.id}/architecture/diagrams`),
      apiFetch(`/projects/${project.id}/adrs`),
    ]);
    setDiagrams(dlist);
    setAdrs(alist);
    if (dlist.length && !activeDiag) setActiveDiag(dlist[0]);
  }

  useEffect(() => {
    load();
  }, [project?.id]);

  if (!project) return <Panel title="Architecture Designer">Select or create a project first.</Panel>;

  async function createDiagram() {
    const nodes = [
      { id: "hmi", label: "Web SCADA HMI", technology: "Next.js / React", kind: "container", x: 60, y: 110 },
      { id: "core", label: "OT Telemetry Service", technology: "Python / FastAPI", kind: "container", x: 300, y: 110 },
      { id: "modbus", label: "Modbus Protocol Adapter", technology: "PyModbus 3.16", kind: "component", x: 540, y: 40 },
      { id: "tsdb", label: "Telemetry Historian", technology: "PostgreSQL 17", kind: "container", x: 540, y: 190 },
    ];
    const edges = [
      { id: "e1", source: "hmi", target: "core", label: "WSS / REST" },
      { id: "e2", source: "core", target: "modbus", label: "Polls Registers" },
      { id: "e3", source: "core", target: "tsdb", label: "Writes Series" },
    ];
    const created = await apiFetch(`/projects/${project.id}/architecture/diagrams`, {
      method: "POST",
      body: JSON.stringify({ name: diagName, diagram_type: diagType, nodes, edges }),
    });
    await load();
    setActiveDiag(created);
  }

  async function createAdr(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch(`/projects/${project.id}/adrs`, {
      method: "POST",
      body: JSON.stringify({
        adr_number: adrNum,
        title: adrTitle,
        problem_statement: adrProblem,
        proposed_solution: adrSolution,
        security_considerations: "Enforces read-only defaults and strict input validation.",
      }),
    });
    await load();
  }

  async function decideAdr(id: string, status: string) {
    await apiFetch(`/adrs/${id}/decision`, {
      method: "POST",
      body: JSON.stringify({ status, note: "Principal Architect Review" }),
    });
    await load();
  }

  const flowNodes: Node[] = (activeDiag?.nodes || []).map((n: any, idx: number) => ({
    id: n.id,
    position: { x: n.x ?? idx * 180, y: n.y ?? 100 },
    data: { label: `${n.label}\n[${n.technology || ""}]` },
    style: {
      background: "#131c2e",
      color: "#f1f5f9",
      border: "1px solid #38bdf8",
      borderRadius: 8,
      fontSize: 11,
      padding: 8,
      width: 170,
    },
  }));
  const flowEdges: Edge[] = (activeDiag?.edges || []).map((e: any) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    label: e.label,
    animated: true,
    style: { stroke: "#38bdf8" },
  }));

  return (
    <div className="space-y-4">
      <Panel
        title={`Architecture Designer (C4 / UML / Deployment) — ${project.name}`}
        actions={
          <div className="flex gap-2">
            <input
              value={diagName}
              onChange={(e) => setDiagName(e.target.value)}
              className="px-2.5 py-1 rounded border text-xs"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
            <select
              value={diagType}
              onChange={(e) => setDiagType(e.target.value)}
              className="px-2.5 py-1 rounded border text-xs"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              <option value="c4_container">C4 Container</option>
              <option value="c4_component">C4 Component</option>
              <option value="uml_component">UML Component</option>
              <option value="uml_sequence">UML Sequence</option>
              <option value="uml_class">UML Class</option>
              <option value="deployment">Deployment</option>
            </select>
            <ActionButton onClick={createDiagram}>+ Create Diagram</ActionButton>
          </div>
        }
      >
        <div className="flex flex-wrap gap-2 mb-3">
          {diagrams.map((d) => (
            <button
              key={d.id}
              onClick={() => setActiveDiag(d)}
              className={`px-3 py-1 rounded border text-xs font-mono cursor-pointer ${
                activeDiag?.id === d.id ? "border-cyan-500 bg-cyan-500/15" : ""
              }`}
              style={{ borderColor: activeDiag?.id === d.id ? undefined : "var(--border-subtle)" }}
            >
              {d.name} ({d.diagram_type})
            </button>
          ))}
        </div>
        {activeDiag && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-8">
              <FlowCanvas nodes={flowNodes} edges={flowEdges} height={320} />
            </div>
            <div className="lg:col-span-4 space-y-2">
              <div className="text-xs font-semibold">Structurizr DSL</div>
              <pre className="p-2 rounded bg-[#060a10] text-cyan-300 text-[11px] font-mono max-h-36 overflow-auto">
                {activeDiag.dsl_text}
              </pre>
              <div className="text-xs font-semibold">Mermaid Definition</div>
              <pre className="p-2 rounded bg-[#060a10] text-emerald-300 text-[11px] font-mono max-h-36 overflow-auto">
                {activeDiag.mermaid_text}
              </pre>
            </div>
          </div>
        )}
      </Panel>

      <Panel title="Architecture Decision Records (ADR Repository)">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <form onSubmit={createAdr} className="space-y-2 text-xs">
            <input
              value={adrNum}
              onChange={(e) => setAdrNum(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded border font-mono"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              required
            />
            <input
              value={adrTitle}
              onChange={(e) => setAdrTitle(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded border"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              required
            />
            <textarea
              value={adrProblem}
              onChange={(e) => setAdrProblem(e.target.value)}
              rows={2}
              className="w-full px-2.5 py-1.5 rounded border"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
            <textarea
              value={adrSolution}
              onChange={(e) => setAdrSolution(e.target.value)}
              rows={2}
              className="w-full px-2.5 py-1.5 rounded border"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
            <ActionButton type="submit">Record ADR</ActionButton>
          </form>

          <div className="lg:col-span-2 space-y-2">
            {adrs.map((a) => (
              <div
                key={a.id}
                className="p-3 rounded border text-xs flex flex-wrap justify-between gap-2"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              >
                <div>
                  <div className="font-semibold">
                    {a.adr_number}: {a.title} (v{a.version})
                  </div>
                  <div className="opacity-80 mt-0.5">{a.proposed_solution}</div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge label={a.status} tone={a.status === "accepted" ? "ok" : "warn"} />
                  {a.status !== "accepted" && (
                    <ActionButton onClick={() => decideAdr(a.id, "accepted")} variant="success">
                      Approve ADR
                    </ActionButton>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </Panel>
    </div>
  );
}

export function ArchToDevEngineView({ project }: { project: any }) {
  const [components, setComponents] = useState<any[]>([]);
  const [workspaces, setWorkspaces] = useState<any[]>([]);
  const [reqs, setReqs] = useState<any[]>([]);
  const [code, setCode] = useState("COMP-MODBUS-01");
  const [name, setName] = useState("Modbus Telemetry Collector");
  const [level, setLevel] = useState("component");
  const [resp, setResp] = useState("Poll holding and input registers from PLC-WT-01 and publish scaled readings.");
  const [tech, setTech] = useState("Python 3.13 / PyModbus / AsyncIO");
  const [linkedReqId, setLinkedReqId] = useState("");
  const [wsId, setWsId] = useState("");
  const [pkgName, setPkgName] = useState("water_telemetry");
  const [preview, setPreview] = useState<any>(null);
  const [taskResult, setTaskResult] = useState<any>(null);

  async function load() {
    if (!project) return;
    const [cl, wl, rl] = await Promise.all([
      apiFetch(`/projects/${project.id}/architecture/components`),
      apiFetch(`/projects/${project.id}/python-workspaces`),
      apiFetch(`/projects/${project.id}/requirements`),
    ]);
    setComponents(cl);
    setWorkspaces(wl);
    setReqs(rl);
    if (wl.length && !wsId) setWsId(wl[0].id);
    if (rl.length && !linkedReqId) setLinkedReqId(rl[0].id);
  }

  useEffect(() => {
    load();
  }, [project?.id]);

  if (!project) return <Panel title="Architecture-to-Development Engine">Select or create a project first.</Panel>;

  async function addComponent(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch(`/projects/${project.id}/architecture/components`, {
      method: "POST",
      body: JSON.stringify({
        code,
        name,
        hierarchy_level: level,
        technical_responsibility: resp,
        technology: tech,
        inputs: ["modbus_registers"],
        outputs: ["scaled_telemetry"],
        linked_requirement_id: linkedReqId || null,
      }),
    });
    await load();
  }

  async function scaffold(approveWrite: boolean) {
    if (!wsId) return;
    const res = await apiFetch(`/projects/${project.id}/architecture/scaffold`, {
      method: "POST",
      body: JSON.stringify({
        workspace_id: wsId,
        package_name: pkgName,
        approve_write: approveWrite,
      }),
    });
    setPreview(res);
  }

  async function generateTasks() {
    const res = await apiFetch(`/projects/${project.id}/tasks/generate-from-architecture`, {
      method: "POST",
      body: JSON.stringify({ auto_assign: true }),
    });
    setTaskResult(res);
  }

  return (
    <div className="space-y-4">
      <Panel title={`Architecture Decomposition & Code Scaffolding — ${project.name}`}>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <form onSubmit={addComponent} className="space-y-2 text-xs">
            <select
              value={level}
              onChange={(e) => setLevel(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded border font-mono"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              {["programme", "project", "system", "subsystem", "component", "module", "epic", "story", "task", "subtask"].map((lv) => (
                <option key={lv} value={lv}>
                  Level: {lv}
                </option>
              ))}
            </select>
            <input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="Component Code"
              className="w-full px-2.5 py-1.5 rounded border font-mono"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              required
            />
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Component Name"
              className="w-full px-2.5 py-1.5 rounded border"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              required
            />
            <textarea
              value={resp}
              onChange={(e) => setResp(e.target.value)}
              rows={2}
              className="w-full px-2.5 py-1.5 rounded border"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
            <input
              value={tech}
              onChange={(e) => setTech(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded border"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            />
            <select
              value={linkedReqId}
              onChange={(e) => setLinkedReqId(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded border font-mono"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              <option value="">Link Requirement (Optional)</option>
              {reqs.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.code} — {r.title}
                </option>
              ))}
            </select>
            <ActionButton type="submit">Add Component</ActionButton>
          </form>

          <div className="lg:col-span-2 space-y-2">
            <div className="flex flex-wrap gap-2 items-center pb-2 border-b text-xs" style={{ borderColor: "var(--border-subtle)" }}>
              <select
                value={wsId}
                onChange={(e) => setWsId(e.target.value)}
                className="px-2 py-1 rounded border font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              >
                <option value="">Target Python Workspace</option>
                {workspaces.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name}
                  </option>
                ))}
              </select>
              <input
                value={pkgName}
                onChange={(e) => setPkgName(e.target.value)}
                className="px-2 py-1 rounded border font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
              <ActionButton onClick={() => scaffold(false)} variant="secondary">
                Preview Python Scaffold
              </ActionButton>
              <ActionButton onClick={() => scaffold(true)} variant="success">
                Approve & Materialize Code
              </ActionButton>
              <ActionButton onClick={generateTasks} variant="primary">
                Generate & Allocate Backlog
              </ActionButton>
            </div>

            {components.map((c) => (
              <div key={c.id} className="p-2.5 rounded border text-xs" style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}>
                <div className="flex justify-between">
                  <span className="font-mono font-semibold text-cyan-400">
                    [{c.hierarchy_level.toUpperCase()}] {c.code} — {c.name}
                  </span>
                  <StatusBadge label={c.approval_status} tone="ok" />
                </div>
                <div className="opacity-80 mt-0.5">{c.technical_responsibility}</div>
              </div>
            ))}

            {taskResult && (
              <div className="p-2 rounded border text-xs font-mono text-emerald-400" style={{ borderColor: "var(--border-subtle)" }}>
                Generated {taskResult.created_count} skill-allocated tasks from architecture components!
              </div>
            )}
            {preview && (
              <pre className="p-2.5 rounded bg-[#060a10] text-cyan-300 text-[11px] font-mono max-h-48 overflow-auto">
                {JSON.stringify(preview, null, 2)}
              </pre>
            )}
          </div>
        </div>
      </Panel>
    </div>
  );
}

export function TasksTeamTraceabilityView({ project }: { project: any }) {
  const [tasks, setTasks] = useState<any[]>([]);
  const [skills, setSkills] = useState<any[]>([]);
  const [reviews, setReviews] = useState<any[]>([]);
  const [trace, setTrace] = useState<any>(null);
  const [githubState, setGithubState] = useState<any>(null);
  const [repoName, setRepoName] = useState("forgeot-org/water-station-plc");
  const [reviewTaskId, setReviewTaskId] = useState("");
  const [diffSummary, setDiffSummary] = useState("Implemented PyModbus TCP register collector and unit tests");

  async function load() {
    if (!project) return;
    const [tl, sk, rv, tr, gh] = await Promise.all([
      apiFetch(`/projects/${project.id}/tasks`),
      apiFetch(`/projects/${project.id}/skills-matrix`),
      apiFetch(`/projects/${project.id}/reviews`),
      apiFetch(`/projects/${project.id}/traceability`),
      apiFetch(`/projects/${project.id}/github`),
    ]);
    setTasks(tl);
    setSkills(sk);
    setReviews(rv);
    setTrace(tr);
    setGithubState(gh);
    if (tl.length && !reviewTaskId) setReviewTaskId(tl[0].id);
  }

  useEffect(() => {
    load();
  }, [project?.id]);

  if (!project) return <Panel title="Tasks, Team & Traceability">Select or create a project first.</Panel>;

  async function moveTask(taskId: string, status: string) {
    await apiFetch(`/tasks/${taskId}`, { method: "PATCH", body: JSON.stringify({ status }) });
    await load();
  }

  async function submitReview() {
    if (!reviewTaskId) return;
    await apiFetch(`/projects/${project.id}/reviews`, {
      method: "POST",
      body: JSON.stringify({ task_id: reviewTaskId, branch_name: "feature/modbus", diff_summary: diffSummary }),
    });
    await load();
  }

  async function approveReview(reviewId: string) {
    await apiFetch(`/reviews/${reviewId}/decide`, {
      method: "POST",
      body: JSON.stringify({ status: "approved", comment: "Verified tests and OT safety guards." }),
    });
    await load();
  }

  async function connectGithub() {
    await apiFetch(`/projects/${project.id}/github`, {
      method: "PUT",
      body: JSON.stringify({ repo_full_name: repoName, mode: "test_double" }),
    });
    await load();
  }

  async function createGhIssueAndPr() {
    await apiFetch(`/projects/${project.id}/github/issues`, {
      method: "POST",
      body: JSON.stringify({ title: "Track PLC Modbus Collector", body: "Linked from ForgeOT backlog" }),
    });
    await apiFetch(`/projects/${project.id}/github/pulls`, {
      method: "POST",
      body: JSON.stringify({ title: "feat: modbus telemetry collector", head: "feature/modbus", base: "main" }),
    });
    await load();
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <Panel title="Engineering Backlog & Task Board" className="lg:col-span-7 space-y-2">
          <div className="space-y-2 max-h-80 overflow-y-auto text-xs">
            {tasks.map((t) => (
              <div key={t.id} className="p-2.5 rounded border flex flex-wrap items-center justify-between gap-2" style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}>
                <div>
                  <div className="font-mono font-semibold text-cyan-400">
                    {t.task_code}: {t.title}
                  </div>
                  <div className="opacity-75">
                    Skills: {(t.required_skills || []).join(", ")} • Est: {t.estimated_hours}h • Review: {t.review_status}
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <StatusBadge label={t.status} tone={t.status === "done" ? "ok" : "info"} />
                  {t.status !== "done" && (
                    <ActionButton onClick={() => moveTask(t.id, "in_progress")} variant="secondary">
                      Start
                    </ActionButton>
                  )}
                  {t.status !== "done" && (
                    <ActionButton onClick={() => moveTask(t.id, "done")} variant="success">
                      Done
                    </ActionButton>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="Developer Skills Matrix & Workload" className="lg:col-span-5">
          <div className="space-y-2 max-h-80 overflow-y-auto text-xs">
            {skills.map((s) => (
              <div key={s.user_id} className="p-2.5 rounded border" style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}>
                <div className="flex justify-between font-medium mb-1">
                  <span>{s.full_name} ({s.role})</span>
                  <span className="font-mono text-cyan-400">
                    Load {s.active_task_count}/{s.max_concurrent_tasks}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5 font-mono text-[10px]">
                  {Object.entries(s.skills || {}).map(([k, v]) => (
                    <span key={k} className="px-1.5 py-0.5 rounded bg-slate-800/70">
                      {k}:{String(v)}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Panel title="Code Reviews & GitHub Repository Sync">
          <div className="space-y-2 text-xs">
            <div className="flex gap-2">
              <select
                value={reviewTaskId}
                onChange={(e) => setReviewTaskId(e.target.value)}
                className="px-2 py-1 rounded border font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              >
                {tasks.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.task_code}
                  </option>
                ))}
              </select>
              <input
                value={diffSummary}
                onChange={(e) => setDiffSummary(e.target.value)}
                className="flex-1 px-2 py-1 rounded border"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
              <ActionButton onClick={submitReview}>Request Review</ActionButton>
            </div>
            {reviews.map((r) => (
              <div key={r.id} className="p-2 rounded border flex items-center justify-between" style={{ borderColor: "var(--border-subtle)" }}>
                <div>
                  <span className="font-mono">{r.branch_name}</span> — {r.diff_summary}
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge label={r.status} tone={r.status === "approved" ? "ok" : "warn"} />
                  {r.status !== "approved" && (
                    <ActionButton onClick={() => approveReview(r.id)} variant="success">
                      Approve
                    </ActionButton>
                  )}
                </div>
              </div>
            ))}
            <div className="pt-2 border-t flex gap-2" style={{ borderColor: "var(--border-subtle)" }}>
              <input
                value={repoName}
                onChange={(e) => setRepoName(e.target.value)}
                className="flex-1 px-2 py-1 rounded border font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              />
              <ActionButton onClick={connectGithub} variant="secondary">
                Connect Repo
              </ActionButton>
              <ActionButton onClick={createGhIssueAndPr} variant="primary">
                Sync Issue & PR
              </ActionButton>
            </div>
            {githubState?.configured && (
              <div className="font-mono text-[11px] opacity-80">
                Repo: {githubState.repo_full_name} ({githubState.mode}) • Issues: {githubState.sync_state?.issues?.length || 0} • PRs:{" "}
                {githubState.sync_state?.pulls?.length || 0}
              </div>
            )}
          </div>
        </Panel>

        <Panel title="End-to-End Traceability Matrix (Req → ADR → Comp → Task → PR → Test)">
          <div className="space-y-2 text-xs">
            {trace?.summary && (
              <div className="flex flex-wrap gap-2 font-mono text-[11px] pb-2 border-b" style={{ borderColor: "var(--border-subtle)" }}>
                <span>Reqs: {trace.summary.requirements}</span>
                <span>ADRs: {trace.summary.adrs}</span>
                <span>Components: {trace.summary.components}</span>
                <span>Tasks Done: {trace.summary.tasks_done}/{trace.summary.tasks}</span>
                <span>Tests Passed: {trace.summary.tests_passed}</span>
              </div>
            )}
            {(trace?.requirements_matrix || []).map((row: any) => (
              <div key={row.requirement_id} className="p-2 rounded border flex items-center justify-between" style={{ borderColor: "var(--border-subtle)" }}>
                <div>
                  <span className="font-mono font-semibold">{row.requirement_code}</span> — {row.title}
                  <div className="font-mono text-[11px] opacity-75">
                    ADRs:{row.adr_count} • Comps:{row.component_count} • Tasks:{row.tasks_done}/{row.task_count} • Tests:{row.test_runs}
                  </div>
                </div>
                <StatusBadge
                  label={row.coverage_state}
                  tone={row.coverage_state === "verified" ? "ok" : row.coverage_state === "in_progress" ? "info" : "warn"}
                />
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
