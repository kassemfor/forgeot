"use client";

import dynamic from "next/dynamic";
import React from "react";

const MonacoEditor = dynamic(() => import("@monaco-editor/react"), {
  ssr: false,
  loading: () => (
    <div className="h-[420px] flex items-center justify-center text-xs font-mono opacity-70">
      Loading Monaco Code Editor...
    </div>
  ),
});

export function CodeEditorPane({
  value,
  onChange,
  language = "python",
  theme = "vs-dark",
  height = "420px",
  readOnly = false,
}: {
  value: string;
  onChange?: (val: string) => void;
  language?: string;
  theme?: "vs-dark" | "light";
  height?: string;
  readOnly?: boolean;
}) {
  return (
    <div className="border rounded overflow-hidden" style={{ borderColor: "var(--border-subtle)" }}>
      <MonacoEditor
        height={height}
        language={language}
        theme={theme}
        value={value}
        onChange={(v) => onChange?.(v ?? "")}
        options={{
          minimap: { enabled: false },
          fontSize: 13,
          fontFamily: "JetBrains Mono, monospace",
          readOnly,
          automaticLayout: true,
          scrollBeyondLastLine: false,
        }}
      />
    </div>
  );
}
