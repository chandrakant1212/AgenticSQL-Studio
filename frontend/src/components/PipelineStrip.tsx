"use client";

import {
  Activity,
  BarChart3,
  CheckCircle2,
  Code2,
  Database,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Wrench,
} from "lucide-react";
import type { NodeTrace } from "@/lib/types";

const CANONICAL_NODES = [
  { id: "query_planner", label: "Planner", sub: "Router + Qdrant + PydanticAI", icon: Sparkles },
  { id: "sql_generator", label: "SQL Gen", sub: "Schema + KPI RAG", icon: Code2 },
  { id: "sql_validator", label: "AST Guard", sub: "sqlglot Read-Only", icon: ShieldCheck },
  { id: "sql_executor", label: "Executor", sub: "PG / SQLite Runner", icon: Database },
  { id: "error_analyzer", label: "Diagnoser", sub: "PydanticAI Taxonomy", icon: Activity },
  { id: "sql_corrector", label: "Corrector", sub: "Targeted SQL Repair", icon: Wrench },
  { id: "data_analyzer", label: "Insights", sub: "Metric Synthesis", icon: Sparkles },
  { id: "visualizer", label: "Chart Spec", sub: "Auto Visualization", icon: BarChart3 },
  { id: "response_builder", label: "Assembler", sub: "Audit + Answer", icon: CheckCircle2 },
] as const;

interface Props {
  traces: NodeTrace[];
  isStreaming: boolean;
  activeNodeId?: string;
}

export function PipelineStrip({ traces, isStreaming, activeNodeId }: Props) {
  const latestByNode = new Map<string, NodeTrace>();
  const countByNode = new Map<string, number>();

  for (const t of traces) {
    latestByNode.set(t.node, t);
    countByNode.set(t.node, (countByNode.get(t.node) || 0) + 1);
  }

  return (
    <div className="rounded-xl border border-border bg-surface p-4">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            LangGraph 9-Node Execution Pipeline
          </span>
          {isStreaming && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-sky-500/10 px-2 py-0.5 text-[11px] font-medium text-sky-400">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-sky-400" />
              streaming SSE
            </span>
          )}
        </div>
        <span className="font-mono text-[11px] text-slate-500">
          {traces.length} event{traces.length === 1 ? "" : "s"}
        </span>
      </div>

      <div className="grid grid-cols-3 gap-2 md:grid-cols-9">
        {CANONICAL_NODES.map((node) => {
          const trace = latestByNode.get(node.id);
          const visits = countByNode.get(node.id) || 0;
          const isActive = isStreaming && activeNodeId === node.id;
          const status = trace?.status;
          const Icon = status === "blocked" ? ShieldAlert : status === "retried" ? RefreshCw : node.icon;

          let tone = "border-border/80 bg-panel/50 text-slate-500";
          if (isActive) {
            tone = "border-sky-400/70 bg-sky-500/10 text-sky-300 shadow-[0_0_0_1px_rgba(56,189,248,0.2)]";
          } else if (status === "ok") {
            tone = "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
          } else if (status === "retried") {
            tone = "border-amber-500/50 bg-amber-500/10 text-amber-300";
          } else if (status === "blocked") {
            tone = "border-rose-500/50 bg-rose-500/10 text-rose-300";
          } else if (status === "skipped") {
            tone = "border-slate-600/60 bg-slate-800/40 text-slate-400";
          }

          return (
            <div
              key={node.id}
              title={trace ? `${node.label}: ${trace.detail}` : node.sub}
              className={`relative rounded-lg border px-2 py-2.5 transition-all ${tone}`}
            >
              {visits > 1 && (
                <span className="absolute -right-1 -top-1 rounded-full bg-amber-500 px-1.5 text-[10px] font-bold text-slate-950">
                  ×{visits}
                </span>
              )}
              <div className="flex items-center gap-1.5">
                <Icon className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate text-[11px] font-semibold">{node.label}</span>
              </div>
              <div className="mt-1 truncate font-mono text-[10px] opacity-80">
                {trace ? `${trace.duration_ms.toFixed(0)} ms` : "idle"}
              </div>
            </div>
          );
        })}
      </div>

      {traces.length > 0 && (
        <div className="mt-3 max-h-28 overflow-y-auto rounded-lg border border-border/60 bg-canvas/70 px-3 py-2 font-mono text-[11px] text-slate-400">
          {traces.map((t, idx) => (
            <div key={`${t.node}-${idx}`} className="flex items-start gap-2 py-0.5">
              <span className="w-12 shrink-0 text-right text-slate-500">
                {t.duration_ms.toFixed(0)}ms
              </span>
              <span
                className={
                  t.status === "blocked"
                    ? "text-rose-400"
                    : t.status === "retried"
                    ? "text-amber-400"
                    : t.status === "ok"
                    ? "text-emerald-400"
                    : "text-slate-400"
                }
              >
                [{t.node}]
              </span>
              <span className="truncate text-slate-300">{t.detail}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
