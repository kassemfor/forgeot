"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { ActionButton, Panel, StatusBadge } from "@/components/ui/Primitives";

export function AIAssistantView({ orgId, project }: { orgId: string; project: any }) {
  const [prompt, setPrompt] = useState("Generate a PyModbus 3.16 TCP polling script for this project's PLC.");
  const [taskKind, setTaskKind] = useState("modbus_code");
  const [config, setConfig] = useState<any>(null);
  const [logs, setLogs] = useState<any[]>([]);
  const [reply, setReply] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    if (!orgId) return;
    const [cfg, lg] = await Promise.all([
      apiFetch(`/orgs/${orgId}/ai/config`),
      apiFetch(`/orgs/${orgId}/ai/logs`),
    ]);
    setConfig(cfg);
    setLogs(lg);
  }

  useEffect(() => {
    load();
  }, [orgId]);

  async function askAI(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim() || !orgId) return;
    setBusy(true);
    try {
      const res = await apiFetch("/ai/assist", {
        method: "POST",
        body: JSON.stringify({
          org_id: orgId,
          project_id: project?.id || null,
          prompt,
          task_kind: taskKind,
        }),
      });
      setReply(res);
      await load();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <Panel
        title="AI Engineering Assistant (Project-Aware & Redacted)"
        subtitle={`Active Provider: ${config?.provider || "local_deterministic"} • Model: ${config?.model_name || "forgeot-ot-engineer-v1"}`}
      >
        <form onSubmit={askAI} className="space-y-3 text-xs">
          <div className="flex flex-wrap gap-2">
            {[
              ["modbus_code", "Generate Modbus Python"],
              ["register_map", "Design Register Map"],
              ["telemetry_analysis", "Analyze Device Telemetry"],
              ["code_review", "Review Code"],
              ["linux_troubleshoot", "Linux Troubleshoot"],
              ["chat", "Architecture / General"],
            ].map(([k, lbl]) => (
              <button
                type="button"
                key={k}
                onClick={() => setTaskKind(k)}
                className={`px-2.5 py-1 rounded border cursor-pointer ${
                  taskKind === k ? "border-cyan-500 bg-cyan-500/20" : ""
                }`}
                style={{ borderColor: taskKind === k ? undefined : "var(--border-subtle)" }}
              >
                {lbl}
              </button>
            ))}
          </div>

          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            rows={3}
            placeholder="Ask about Python, Linux, TCP/IP, Modbus hex frames (e.g. 00 01 00 00 00 06 01 03 00 00 00 04), or architecture..."
            className="w-full p-2.5 rounded border font-mono"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
          />
          <ActionButton type="submit" disabled={busy}>
            {busy ? "Analyzing Project Context..." : "Ask ForgeOT Assistant"}
          </ActionButton>
        </form>

        {reply && (
          <div className="mt-4 p-3 rounded border space-y-2" style={{ backgroundColor: "#070c14", borderColor: "var(--border-subtle)" }}>
            <div className="flex items-center justify-between text-xs">
              <StatusBadge label={`${reply.provider} (${reply.token_estimate} tok)`} tone="info" />
              {reply.requires_human_approval && (
                <StatusBadge label="HUMAN OPERATOR APPROVAL REQUIRED FOR HARDWARE ACTIONS" tone="crit" />
              )}
            </div>
            <pre className="whitespace-pre-wrap text-xs font-mono text-slate-200">{reply.response}</pre>
          </div>
        )}
      </Panel>

      <Panel title="Redacted AI Audit Trail">
        <div className="space-y-2 max-h-64 overflow-y-auto text-xs font-mono">
          {logs.map((l) => (
            <div key={l.id} className="p-2 rounded border" style={{ borderColor: "var(--border-subtle)" }}>
              <div className="text-cyan-400">[{l.task_kind}] {l.redacted_prompt}</div>
              <div className="opacity-75 mt-1 truncate">{l.redacted_response}</div>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}

export function DocumentationView({ project }: { project: any }) {
  const [docs, setDocs] = useState<any[]>([]);
  const [title, setTitle] = useState("PLC Commissioning & IEC 62443 Runbook");
  const [content, setContent] = useState("# Commissioning Runbook\n\n- Verify simulation safety before physical edge binding.\n- Validate Modbus CRC-16 and timeout parameters.");

  async function load() {
    if (!project) return;
    setDocs(await apiFetch(`/projects/${project.id}/documents`));
  }

  useEffect(() => {
    load();
  }, [project?.id]);

  if (!project) return <Panel title="Engineering Documentation">Select or create a project first.</Panel>;

  async function saveDoc(e: React.FormEvent) {
    e.preventDefault();
    await apiFetch(`/projects/${project.id}/documents`, {
      method: "POST",
      body: JSON.stringify({ title, content_markdown: content }),
    });
    await load();
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <Panel title={`Author Engineering Standard / Doc — ${project.name}`}>
        <form onSubmit={saveDoc} className="space-y-2.5 text-xs">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded border"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            required
          />
          <textarea
            value={content}
            onChange={(e) => setContent(e.target.value)}
            rows={10}
            className="w-full px-2.5 py-1.5 rounded border font-mono"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
          />
          <ActionButton type="submit">Save Document</ActionButton>
        </form>
      </Panel>

      <Panel title="Project Knowledge Base">
        <div className="space-y-3 text-xs">
          {docs.map((d) => (
            <div key={d.id} className="p-3 rounded border" style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}>
              <div className="font-semibold mb-1">{d.title} (v{d.version})</div>
              <pre className="whitespace-pre-wrap font-mono opacity-85">{d.content_markdown}</pre>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}

export function EdgeGatewayView({ project }: { project: any }) {
  const [agents, setAgents] = useState<any[]>([]);
  const [name, setName] = useState("plant-dmz-gateway-01");
  const [site, setSite] = useState("WaterPlant-DMZ-Zone2");
  const [subnet, setSubnet] = useState("10.20.1.0/24");
  const [enrollResult, setEnrollResult] = useState<any>(null);

  async function load() {
    if (!project) return;
    setAgents(await apiFetch(`/projects/${project.id}/edge-agents`));
  }

  useEffect(() => {
    load();
  }, [project?.id]);

  if (!project) return <Panel title="Edge Gateway Management">Select or create a project first.</Panel>;

  async function registerAgent(e: React.FormEvent) {
    e.preventDefault();
    const res = await apiFetch(`/projects/${project.id}/edge-agents`, {
      method: "POST",
      body: JSON.stringify({ name, site_name: site, allowlisted_subnets: [subnet] }),
    });
    setEnrollResult(res);
    await load();
  }

  async function revokeAgent(id: string) {
    await apiFetch(`/edge-agents/${id}/revoke`, { method: "POST" });
    await load();
  }

  return (
    <div className="space-y-4">
      <Panel
        title={`Edge Gateway Management (Outbound mTLS & Read-Only Safety) — ${project.name}`}
        subtitle="Customer OT networks remain unexposed; Edge Agents authenticate outbound with X.509 mTLS certificates"
      >
        <form onSubmit={registerAgent} className="grid grid-cols-1 md:grid-cols-4 gap-2 text-xs mb-4">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Gateway Name"
            className="px-2.5 py-1.5 rounded border font-mono"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            required
          />
          <input
            value={site}
            onChange={(e) => setSite(e.target.value)}
            placeholder="OT Site / Zone"
            className="px-2.5 py-1.5 rounded border"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
          />
          <input
            value={subnet}
            onChange={(e) => setSubnet(e.target.value)}
            placeholder="Allowlisted OT Subnet"
            className="px-2.5 py-1.5 rounded border font-mono"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
          />
          <ActionButton type="submit">+ Register Edge Gateway</ActionButton>
        </form>

        {enrollResult && (
          <div className="mb-4 p-3 rounded border text-xs font-mono bg-[#060a10] text-emerald-300" style={{ borderColor: "var(--border-subtle)" }}>
            Agent Registered: <b>{enrollResult.id}</b> | One-Time Enrollment Token: <b>{enrollResult.enrollment_token}</b>
            <div className="mt-1 opacity-80">
              Install command: FORGEOT_AGENT_ID={enrollResult.id} FORGEOT_ENROLLMENT_TOKEN={enrollResult.enrollment_token} python3 -m core.agent
            </div>
          </div>
        )}

        <div className="space-y-2 text-xs">
          {agents.map((a) => (
            <div key={a.id} className="p-3 rounded border flex flex-wrap justify-between items-center gap-2" style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}>
              <div>
                <div className="font-semibold flex items-center gap-2">
                  <span>{a.name} ({a.site_name})</span>
                  <StatusBadge label={a.status} tone={a.revoked ? "crit" : a.status === "online" ? "ok" : "warn"} />
                </div>
                <div className="font-mono opacity-80 mt-0.5">
                  Config v{a.config_version} • Read-Only: {String(a.config?.read_only_mode)} • Sig: {a.config_signature?.slice(0, 16)}...
                </div>
              </div>
              {!a.revoked && (
                <ActionButton onClick={() => revokeAgent(a.id)} variant="danger">
                  Emergency Revoke
                </ActionButton>
              )}
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}

export function AdministrationView({ orgId }: { orgId: string }) {
  const [members, setMembers] = useState<any[]>([]);
  const [audits, setAudits] = useState<any[]>([]);
  const [roles, setRoles] = useState<any[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("junior_developer");
  const [inviteToken, setInviteToken] = useState("");

  async function load() {
    if (!orgId) return;
    const [m, a, r] = await Promise.all([
      apiFetch(`/orgs/${orgId}/members`),
      apiFetch(`/orgs/${orgId}/audit-logs`),
      apiFetch("/admin/roles"),
    ]);
    setMembers(m);
    setAudits(a);
    setRoles(r);
  }

  useEffect(() => {
    load();
  }, [orgId]);

  async function sendInvite(e: React.FormEvent) {
    e.preventDefault();
    const res = await apiFetch(`/orgs/${orgId}/invitations`, {
      method: "POST",
      body: JSON.stringify({ email: inviteEmail, role: inviteRole }),
    });
    setInviteToken(res.invite_token);
    setInviteEmail("");
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Panel title="Organization Members & Invitations">
          <form onSubmit={sendInvite} className="flex flex-wrap gap-2 text-xs mb-3">
            <input
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="developer@company.com"
              className="flex-1 px-2.5 py-1.5 rounded border"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
              required
            />
            <select
              value={inviteRole}
              onChange={(e) => setInviteRole(e.target.value)}
              className="px-2.5 py-1.5 rounded border font-mono"
              style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
            >
              {roles.map((r) => (
                <option key={r.role} value={r.role}>
                  {r.role}
                </option>
              ))}
            </select>
            <ActionButton type="submit">Invite User</ActionButton>
          </form>
          {inviteToken && (
            <div className="mb-2 p-2 rounded border font-mono text-[11px] text-emerald-400" style={{ borderColor: "var(--border-subtle)" }}>
              Invitation Token: {inviteToken}
            </div>
          )}
          <div className="space-y-1.5 text-xs">
            {members.map((m) => (
              <div key={m.user_id} className="p-2 rounded border flex justify-between" style={{ borderColor: "var(--border-subtle)" }}>
                <span>{m.full_name} ({m.email})</span>
                <StatusBadge label={m.role} tone="info" />
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="Security & OT Audit Trail">
          <div className="space-y-1.5 max-h-80 overflow-y-auto text-xs font-mono">
            {audits.map((a) => (
              <div key={a.id} className="p-2 rounded border" style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}>
                <div className="flex justify-between">
                  <span className="text-cyan-400">{a.action}</span>
                  <span>{new Date(a.created_at).toLocaleTimeString()}</span>
                </div>
                <div className="opacity-75 text-[11px]">{a.resource_type}: {JSON.stringify(a.details)}</div>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
