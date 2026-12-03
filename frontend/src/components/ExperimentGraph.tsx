import {
  Background,
  Controls,
  type Edge,
  type Node,
  Position,
  ReactFlow,
  ReactFlowProvider,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo } from "react";

interface PipelineNode {
  id: string;
  type: string;
  params: Record<string, unknown>;
  materialize?: boolean;
  node_env?: string | null;
}

interface PipelineEdge {
  from: string;
  to: string;
  output_key?: string;
  input_key?: string;
}

interface Props {
  nodes: PipelineNode[];
  edges: PipelineEdge[];
  defaultNodeEnv?: string | null;
}

function layoutNodes(
  pipelineNodes: PipelineNode[],
  pipelineEdges: PipelineEdge[],
  defaultNodeEnv?: string | null,
): Node[] {
  const adj: Record<string, string[]> = {};
  const inDeg: Record<string, number> = {};

  for (const n of pipelineNodes) {
    adj[n.id] = [];
    inDeg[n.id] = 0;
  }
  for (const e of pipelineEdges) {
    adj[e.from]?.push(e.to);
    inDeg[e.to] = (inDeg[e.to] || 0) + 1;
  }

  const layers: string[][] = [];
  let queue = Object.keys(inDeg).filter((k) => inDeg[k] === 0);

  while (queue.length > 0) {
    layers.push([...queue]);
    const next: string[] = [];
    for (const n of queue) {
      for (const t of adj[n] || []) {
        inDeg[t]--;
        if (inDeg[t] === 0) next.push(t);
      }
    }
    queue = next;
  }

  const nodeMap = Object.fromEntries(pipelineNodes.map((n) => [n.id, n]));
  const NODE_W = 200;
  const NODE_H = 60;
  const GAP_X = 80;
  const GAP_Y = 40;

  const result: Node[] = [];
  for (let li = 0; li < layers.length; li++) {
    const layer = layers[li];
    const totalH = layer.length * NODE_H + (layer.length - 1) * GAP_Y;
    const startY = -totalH / 2;

    for (let ni = 0; ni < layer.length; ni++) {
      const nid = layer[ni];
      const pn = nodeMap[nid];
      const envLabel = pn?.node_env || defaultNodeEnv;
      const envSuffix = envLabel ? `\nenv: ${envLabel}` : "";
      result.push({
        id: nid,
        position: {
          x: li * (NODE_W + GAP_X),
          y: startY + ni * (NODE_H + GAP_Y),
        },
        data: { label: `${nid}\n(${pn?.type || "?"})${envSuffix}` },
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        style: {
          background: pn?.materialize ? "#dbeafe" : "#f8fafc",
          border: "1px solid #cbd5e1",
          borderRadius: "8px",
          padding: "8px 12px",
          fontSize: "12px",
          fontFamily: "'JetBrains Mono', monospace",
          whiteSpace: "pre-line" as const,
          width: NODE_W,
        },
      });
    }
  }
  return result;
}

function PipelineGraphInner({
  nodes: pipelineNodes,
  edges: pipelineEdges,
  defaultNodeEnv,
}: Props) {
  const rfNodes = useMemo(
    () => layoutNodes(pipelineNodes, pipelineEdges, defaultNodeEnv),
    [pipelineNodes, pipelineEdges, defaultNodeEnv],
  );

  const rfEdges: Edge[] = useMemo(
    () =>
      pipelineEdges.map((e, i) => ({
        id: `e-${i}`,
        source: e.from,
        target: e.to,
        label: e.output_key || e.input_key || undefined,
        animated: true,
        style: { stroke: "#94a3b8" },
      })),
    [pipelineEdges],
  );

  return (
    <ReactFlow
      nodes={rfNodes}
      edges={rfEdges}
      fitView
      proOptions={{ hideAttribution: true }}
      nodesDraggable={false}
      nodesConnectable={false}
    >
      <Background />
      <Controls showInteractive={false} />
    </ReactFlow>
  );
}

export default function ExperimentGraph(props: Props) {
  return (
    <ReactFlowProvider>
      <PipelineGraphInner {...props} />
    </ReactFlowProvider>
  );
}
