"use client";

import React from "react";

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className = "",
}: {
  title?: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`rounded-lg border p-4 ${className}`}
      style={{
        backgroundColor: "var(--bg-panel)",
        borderColor: "var(--border-subtle)",
      }}
    >
      {(title || actions) && (
        <div
          className="flex flex-wrap items-center justify-between gap-2 pb-3 mb-3 border-b"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <div>
            {title && <h3 className="text-sm font-semibold tracking-wide uppercase">{title}</h3>}
            {subtitle && (
              <p className="text-xs mt-0.5" style={{ color: "var(--text-secondary)" }}>
                {subtitle}
              </p>
            )}
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function StatusBadge({
  label,
  tone = "neutral",
}: {
  label: string;
  tone?: "ok" | "warn" | "crit" | "info" | "neutral";
}) {
  const styles: Record<string, string> = {
    ok: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
    warn: "bg-amber-500/15 text-amber-400 border-amber-500/30",
    crit: "bg-rose-500/15 text-rose-400 border-rose-500/30",
    info: "bg-cyan-500/15 text-cyan-400 border-cyan-500/30",
    neutral: "bg-slate-500/15 text-slate-400 border-slate-500/30",
  };
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-mono font-medium rounded border ${styles[tone]}`}
    >
      {label}
    </span>
  );
}

export function KpiTile({
  label,
  value,
  sub,
  tone = "info",
}: {
  label: string;
  value: string | number;
  sub?: string;
  tone?: "ok" | "warn" | "crit" | "info";
}) {
  const accent: Record<string, string> = {
    ok: "var(--status-ok)",
    warn: "var(--status-warn)",
    crit: "var(--status-crit)",
    info: "var(--accent-primary)",
  };
  return (
    <div
      className="rounded-lg border p-3.5 flex flex-col justify-between"
      style={{
        backgroundColor: "var(--bg-elevated)",
        borderColor: "var(--border-subtle)",
        borderLeftWidth: "3px",
        borderLeftColor: accent[tone],
      }}
    >
      <span className="text-[11px] font-medium uppercase tracking-wider" style={{ color: "var(--text-secondary)" }}>
        {label}
      </span>
      <span className="text-2xl font-bold font-mono mt-1">{value}</span>
      {sub && (
        <span className="text-[11px] mt-1 font-mono" style={{ color: "var(--text-secondary)" }}>
          {sub}
        </span>
      )}
    </div>
  );
}

export function ActionButton({
  children,
  onClick,
  variant = "primary",
  disabled = false,
  type = "button",
  className = "",
}: {
  children: React.ReactNode;
  onClick?: () => void;
  variant?: "primary" | "secondary" | "danger" | "success";
  disabled?: boolean;
  type?: "button" | "submit";
  className?: string;
}) {
  const cls: Record<string, string> = {
    primary: "bg-cyan-600 hover:bg-cyan-500 text-white border-cyan-500",
    secondary: "bg-slate-800/70 hover:bg-slate-700 text-slate-200 border-slate-600",
    danger: "bg-rose-600 hover:bg-rose-500 text-white border-rose-500",
    success: "bg-emerald-600 hover:bg-emerald-500 text-white border-emerald-500",
  };
  return (
    <button
      type={type}
      disabled={disabled}
      onClick={onClick}
      className={`px-3 py-1.5 rounded text-xs font-medium border transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${cls[variant]} ${className}`}
    >
      {children}
    </button>
  );
}
