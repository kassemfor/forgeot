"use client";

import React, { useEffect, useRef } from "react";
import { WS_BASE, getStoredToken } from "@/lib/api";
import "@xterm/xterm/css/xterm.css";

export function TerminalPane({ workspaceId }: { workspaceId: string }) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let disposed = false;
    let ws: WebSocket | null = null;
    let term: any = null;

    async function mountTerminal() {
      const [{ Terminal }, { FitAddon }] = await Promise.all([
        import("@xterm/xterm"),
        import("@xterm/addon-fit"),
      ]);
      if (disposed || !containerRef.current) return;

      term = new Terminal({
        cursorBlink: true,
        fontFamily: "JetBrains Mono, monospace",
        fontSize: 13,
        theme: {
          background: "#070b12",
          foreground: "#e2e8f0",
          cursor: "#06b6d4",
        },
      });
      const fit = new FitAddon();
      term.loadAddon(fit);
      term.open(containerRef.current);
      fit.fit();

      const token = getStoredToken() || "";
      ws = new WebSocket(
        `${WS_BASE}/api/v1/ws/linux/${workspaceId}/terminal?token=${encodeURIComponent(token)}`
      );

      ws.onopen = () => {
        term.writeln("\x1b[36m[ForgeOT Linux Lab PTY Connected]\x1b[0m");
        ws?.send(JSON.stringify({ resize: { cols: term.cols, rows: term.rows } }));
      };
      ws.onmessage = (ev) => {
        term.write(ev.data);
      };
      ws.onclose = () => {
        term.writeln("\r\n\x1b[33m[PTY Session Closed]\x1b[0m");
      };
      term.onData((data: string) => {
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(data);
        }
      });
    }

    mountTerminal();

    return () => {
      disposed = true;
      ws?.close();
      term?.dispose();
    };
  }, [workspaceId]);

  return (
    <div
      ref={containerRef}
      className="w-full h-[360px] rounded border p-1 bg-[#070b12]"
      style={{ borderColor: "var(--border-subtle)" }}
    />
  );
}
