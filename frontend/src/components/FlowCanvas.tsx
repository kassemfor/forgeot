"use client";

import React from "react";
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

export function FlowCanvas({
  nodes,
  edges,
  height = 380,
}: {
  nodes: Node[];
  edges: Edge[];
  height?: number;
}) {
  return (
    <div
      style={{ height, borderColor: "var(--border-subtle)", backgroundColor: "var(--bg-input)" }}
      className="w-full rounded-lg border overflow-hidden"
    >
      <ReactFlow nodes={nodes} edges={edges} fitView proOptions={{ hideAttribution: true }}>
        <Background gap={20} size={1} color="#24324a" />
        <Controls />
        <MiniMap
          nodeColor={() => "#06b6d4"}
          maskColor="rgba(8, 13, 22, 0.7)"
          style={{ backgroundColor: "#0f1724" }}
        />
      </ReactFlow>
    </div>
  );
}
