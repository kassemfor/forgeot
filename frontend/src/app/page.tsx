"use client";

import React, { useEffect, useState } from "react";
import {
  Activity,
  Bot,
  Boxes,
  Cable,
  Code2,
  Cpu,
  Factory,
  FileText,
  FolderKanban,
  GitBranch,
  LayoutDashboard,
  ListTodo,
  Network,
  Router,
  Shield,
  Sun,
  Moon,
  Terminal,
  LogOut,
} from "lucide-react";
import { apiFetch, getStoredToken, setStoredToken } from "@/lib/api";
import { ActionButton, StatusBadge } from "@/components/ui/Primitives";
import { CommandCenterView, ProjectsView } from "@/components/modules/CommandCenterView";
import { LinuxLabView, PythonStudioView } from "@/components/modules/DevLabsView";
import { ModbusWorkbenchView, NetworkStudioView } from "@/components/modules/NetworkModbusView";
import { DeviceInventoryView, VirtualFactoryView } from "@/components/modules/FactoryDevicesView";
import {
  ArchitectureDesignerView,
  ArchToDevEngineView,
  TasksTeamTraceabilityView,
} from "@/components/modules/ArchTasksView";
import {
  AdministrationView,
  AIAssistantView,
  DocumentationView,
  EdgeGatewayView,
} from "@/components/modules/AiDocsEdgeAdminView";

const NAV_ITEMS = [
  { id: "command", label: "Engineering Command Center", icon: LayoutDashboard },
  { id: "projects", label: "Projects", icon: FolderKanban },
  { id: "python", label: "Python Development Studio", icon: Code2 },
  { id: "linux", label: "Linux Laboratory", icon: Terminal },
  { id: "network", label: "Network Engineering Studio", icon: Network },
  { id: "modbus", label: "Modbus & RS-485 Workbench", icon: Cable },
  { id: "factory", label: "Virtual Factory", icon: Factory },
  { id: "devices", label: "Device Inventory", icon: Cpu },
  { id: "arch", label: "Architecture Designer", icon: Boxes },
  { id: "arch2dev", label: "Architecture-to-Dev Engine", icon: GitBranch },
  { id: "tasks", label: "Task & Team Management", icon: ListTodo },
  { id: "ai", label: "AI Engineering Assistant", icon: Bot },
  { id: "docs", label: "Documentation", icon: FileText },
  { id: "edge", label: "Edge Gateway Management", icon: Router },
  { id: "admin", label: "Administration", icon: Shield },
];

export default function ForgeOTWorkbench() {
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [activeTab, setActiveTab] = useState("command");
  const [user, setUser] = useState<any>(null);
  const [orgs, setOrgs] = useState<any[]>([]);
  const [activeOrgId, setActiveOrgId] = useState("");
  const [projects, setProjects] = useState<any[]>([]);
  const [activeProject, setActiveProject] = useState<any>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);

  // Auth form state
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("admin@forgeot.local");
  const [password, setPassword] = useState("ForgeOT!Admin2026");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [role, setRole] = useState("engineering_manager");
  const [authError, setAuthError] = useState("");

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  async function hydrateSession() {
    const token = getStoredToken();
    if (!token) {
      setCheckingAuth(false);
      return;
    }
    try {
      const me = await apiFetch("/auth/me");
      setUser(me.user);
      setOrgs(me.organizations || []);
      const oid = me.organizations?.[0]?.id || "";
      setActiveOrgId(oid);
      if (oid) {
        const plist = await apiFetch(`/projects?org_id=${oid}`);
        setProjects(plist);
        if (plist.length) setActiveProject(plist[0]);
      }
    } catch {
      setStoredToken(null);
      setUser(null);
    } finally {
      setCheckingAuth(false);
    }
  }

  useEffect(() => {
    hydrateSession();
  }, []);

  async function refreshProjects(oid: string) {
    if (!oid) return;
    const plist = await apiFetch(`/projects?org_id=${oid}`);
    setProjects(plist);
    if (plist.length && (!activeProject || activeProject.org_id !== oid)) {
      setActiveProject(plist[0]);
    }
  }

  async function handleAuthSubmit(e: React.FormEvent) {
    e.preventDefault();
    setAuthError("");
    try {
      if (authMode === "login") {
        const res = await apiFetch("/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        setStoredToken(res.access_token);
        await hydrateSession();
      } else {
        const res = await apiFetch("/auth/register", {
          method: "POST",
          body: JSON.stringify({
            email,
            full_name: fullName,
            password,
            organization_name: orgName || undefined,
            role,
          }),
        });
        setStoredToken(res.access_token);
        await hydrateSession();
      }
    } catch (err: any) {
      setAuthError(err.message);
    }
  }

  async function handleLogout() {
    try {
      await apiFetch("/auth/logout", { method: "POST" });
    } catch {}
    setStoredToken(null);
    setUser(null);
    setActiveProject(null);
  }

  if (checkingAuth) {
    return (
      <div className="min-h-screen flex items-center justify-center font-mono text-sm">
        Initializing ForgeOT Engineering Workbench...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-screen industrial-grid-bg flex items-center justify-center p-6">
        <div
          className="w-full max-w-md rounded-xl border p-6 shadow-2xl space-y-5"
          style={{ backgroundColor: "var(--bg-panel)", borderColor: "var(--border-strong)" }}
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-lg bg-cyan-500/15 border border-cyan-500/40 flex items-center justify-center">
                <Activity className="w-5 h-5 text-cyan-400" />
              </div>
              <div>
                <h1 className="text-lg font-bold tracking-tight">FORGEOT</h1>
                <p className="text-[11px] font-mono" style={{ color: "var(--text-secondary)" }}>
                  Industrial Software, Network & OT Platform
                </p>
              </div>
            </div>
            <button
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              className="p-1.5 rounded border cursor-pointer"
              style={{ borderColor: "var(--border-subtle)" }}
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>

          <div className="flex gap-2 text-xs">
            <button
              type="button"
              onClick={() => setAuthMode("login")}
              className={`flex-1 py-2 rounded border font-medium cursor-pointer ${
                authMode === "login" ? "bg-cyan-600 text-white border-cyan-500" : ""
              }`}
              style={{ borderColor: authMode === "login" ? undefined : "var(--border-subtle)" }}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setAuthMode("register")}
              className={`flex-1 py-2 rounded border font-medium cursor-pointer ${
                authMode === "register" ? "bg-cyan-600 text-white border-cyan-500" : ""
              }`}
              style={{ borderColor: authMode === "register" ? undefined : "var(--border-subtle)" }}
            >
              Register Engineer
            </button>
          </div>

          <form onSubmit={handleAuthSubmit} className="space-y-3 text-xs">
            {authMode === "register" && (
              <>
                <input
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Full Name"
                  className="w-full px-3 py-2 rounded border"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                  required
                />
                <input
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  placeholder="New Organization Name (optional)"
                  className="w-full px-3 py-2 rounded border"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                />
                <select
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  className="w-full px-3 py-2 rounded border font-mono"
                  style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                >
                  <option value="engineering_manager">Engineering Manager</option>
                  <option value="principal_engineer">Principal Engineer</option>
                  <option value="solution_architect">Solution Architect</option>
                  <option value="senior_developer">Senior Developer</option>
                  <option value="junior_developer">Junior Developer</option>
                  <option value="network_engineer">Network Engineer</option>
                  <option value="ot_engineer">OT Engineer</option>
                </select>
              </>
            )}
            <div>
              <label className="block mb-1">Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full px-3 py-2 rounded border font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                required
              />
            </div>
            <div>
              <label className="block mb-1">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-3 py-2 rounded border font-mono"
                style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
                required
              />
            </div>
            {authError && <div className="text-rose-400 font-mono">{authError}</div>}
            <ActionButton type="submit" variant="primary" className="w-full py-2.5 text-sm">
              {authMode === "login" ? "Authenticate to Workbench" : "Create Engineering Account"}
            </ActionButton>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col industrial-grid-bg">
      {/* Top Industrial Control Header */}
      <header
        className="h-14 border-b px-4 flex items-center justify-between gap-3 sticky top-0 z-20"
        style={{ backgroundColor: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
      >
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <Activity className="w-5 h-5 text-cyan-400" />
            <span className="font-bold tracking-wider text-sm">FORGEOT</span>
          </div>
          <select
            aria-label="Organization"
            value={activeOrgId}
            onChange={(e) => {
              setActiveOrgId(e.target.value);
              refreshProjects(e.target.value);
            }}
            className="px-2.5 py-1 rounded border text-xs font-mono"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
          >
            {orgs.map((o) => (
              <option key={o.id} value={o.id}>
                Org: {o.name} ({o.role})
              </option>
            ))}
          </select>

          <select
            aria-label="Active Project"
            value={activeProject?.id || ""}
            onChange={(e) => {
              const found = projects.find((p) => p.id === e.target.value);
              setActiveProject(found || null);
            }}
            className="px-2.5 py-1 rounded border text-xs font-mono"
            style={{ backgroundColor: "var(--bg-input)", borderColor: "var(--border-subtle)" }}
          >
            <option value="">Select Project...</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                Project: {p.name}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-2.5 text-xs">
          {activeProject && (
            <StatusBadge
              label={`MODE: ${activeProject.environment_mode.toUpperCase()}`}
              tone={activeProject.environment_mode === "hybrid" ? "warn" : "ok"}
            />
          )}
          <span className="hidden md:inline font-mono opacity-80">{user.email}</span>
          <button
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            title="Toggle theme"
            className="p-1.5 rounded border cursor-pointer"
            style={{ borderColor: "var(--border-subtle)" }}
          >
            {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>
          <button
            onClick={handleLogout}
            title="Logout"
            className="p-1.5 rounded border cursor-pointer hover:text-rose-400"
            style={{ borderColor: "var(--border-subtle)" }}
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </header>

      <div className="flex flex-1 overflow-hidden">
        {/* 15-Module Engineering Navigation Rail */}
        <aside
          className="w-60 shrink-0 border-r overflow-y-auto p-2 space-y-0.5"
          style={{ backgroundColor: "var(--bg-panel)", borderColor: "var(--border-subtle)" }}
        >
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded text-xs text-left transition-colors cursor-pointer ${
                  active
                    ? "bg-cyan-600/20 text-cyan-300 border border-cyan-500/40 font-medium"
                    : "hover:bg-slate-800/40"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </aside>

        {/* Main Active Engineering Workspace */}
        <main className="flex-1 overflow-y-auto p-5">
          {activeTab === "command" && (
            <CommandCenterView
              orgId={activeOrgId}
              onSelectProject={(p) => {
                setActiveProject(p);
                setActiveTab("factory");
              }}
              onNavigate={setActiveTab}
            />
          )}
          {activeTab === "projects" && (
            <ProjectsView
              orgId={activeOrgId}
              selectedProject={activeProject}
              onSelectProject={(p) => {
                setActiveProject(p);
                refreshProjects(activeOrgId);
              }}
            />
          )}
          {activeTab === "python" && <PythonStudioView project={activeProject} theme={theme} />}
          {activeTab === "linux" && <LinuxLabView project={activeProject} />}
          {activeTab === "network" && <NetworkStudioView project={activeProject} />}
          {activeTab === "modbus" && <ModbusWorkbenchView project={activeProject} />}
          {activeTab === "factory" && <VirtualFactoryView project={activeProject} />}
          {activeTab === "devices" && <DeviceInventoryView project={activeProject} />}
          {activeTab === "arch" && <ArchitectureDesignerView project={activeProject} />}
          {activeTab === "arch2dev" && <ArchToDevEngineView project={activeProject} />}
          {activeTab === "tasks" && <TasksTeamTraceabilityView project={activeProject} />}
          {activeTab === "ai" && <AIAssistantView orgId={activeOrgId} project={activeProject} />}
          {activeTab === "docs" && <DocumentationView project={activeProject} />}
          {activeTab === "edge" && <EdgeGatewayView project={activeProject} />}
          {activeTab === "admin" && <AdministrationView orgId={activeOrgId} />}
        </main>
      </div>
    </div>
  );
}
