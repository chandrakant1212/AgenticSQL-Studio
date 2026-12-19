"use client";

import {
  Activity,
  BarChart3,
  CheckCircle2,
  Code2,
  Compass,
  Database,
  FileText,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Wrench,
} from "lucide-react";
import type { NodeTrace } from "@/lib/types";

const CANONICAL_NODES = [
  { id: "query_planner", label: "Planner", sub: "Router, Qdrant & structured plan", icon: Compass },
  { id: "sql_generator", label: "SQL Gen", sub: "Schema & KPI prompt generation", icon: Code2 },
  { id: "sql_validator", label: "AST Guard", sub: "sqlglot read-only verification", icon: ShieldCheck },
  { id: "sql_executor", label: "Executor", sub: "Read-only query execution", icon: Database },
  { id: "error_analyzer", label: "Diagnoser", sub: "Failure classification", icon: Activity },
  { id: "sql_corrector", label: "Corrector", sub: "Targeted SQL rewrite", icon: Wrench },
  { id: "data_analyzer", label: "Insights", sub: "Result summary", icon: FileText },
  { id: "visualizer", label: "Chart Spec", sub: "Chart selection", icon: BarChart3 },
  { id: "response_builder", label: "Assembler", sub: "Audit log & response", icon: CheckCircle2 },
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
    <section className="rounded-lg border border-line bg-surface">
      <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
        <div className="flex items-center gap-2.5">
          <h2 className="text-xs font-medium text-ink">Execution trace</h2>
          {isStreaming && (
            <span className="inline-flex items-center gap-1.5 rounded border border-tealbrand/25 bg-teal-50 px-1.5 py-0.5 text-[11px] font-medium text-tealbrand">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-tealbrand" />
              Running
            </span>
          )}
        </div>
        <span className="tabular-nums font-mono text-[11px] text-ink-muted">
          {traces.length} {traces.length === 1 ? "step" : "steps"}
        </span>
      </div>

      <div className="overflow-x-auto px-3 py-3">
        <div className="grid min-w-[740px] grid-cols-9 gap-1.5">
          {CANONICAL_NODES.map((node) => {
            const trace = latestByNode.get(node.id);
            const visits = countByNode.get(node.id) || 0;
            const isActive = isStreaming && activeNodeId === node.id;
            const status = trace?.status;
            const Icon =
              status === "blocked"
                ? ShieldAlert
                : status === "retried"
                ? RefreshCw
                : node.icon;

            let cardTone = "border-line bg-panel/60 text-ink-muted";
            let dotTone = "bg-stone-300";
            let iconTone = "text-ink-muted";

            if (isActive) {
              cardTone = "border-ink bg-white text-ink shadow-sm";
              dotTone = "bg-ink animate-pulse";
              iconTone = "text-ink";
            } else if (status === "ok") {
              cardTone = "border-emerald-200 bg-emerald-50/70 text-emerald-900";
              dotTone = "bg-emerald-600";
              iconTone = "text-emerald-700";
            } else if (status === "retried") {
              cardTone = "border-amber-200 bg-amber-50/80 text-amber-900";
              dotTone = "bg-amber-600";
              iconTone = "text-amber-700";
            } else if (status === "blocked") {
              cardTone = "border-red-200 bg-red-50/80 text-red-900";
              dotTone = "bg-red-600";
              iconTone = "text-red-700";
            } else if (status === "skipped") {
              cardTone = "border-line bg-stone-100/80 text-ink-muted";
              dotTone = "bg-stone-400";
              iconTone = "text-stone-500";
            }

            return (
              <div
                key={node.id}
                title={trace ? `${node.label}: ${trace.detail}` : node.sub}
                className={`relative rounded-md border px-2 py-2 transition-colors ${cardTone}`}
              >
                {visits > 1 && (
                  <span className="tabular-nums absolute -right-1.5 -top-1.5 rounded bg-amber-600 px-1 py-px font-mono text-[9px] font-semibold leading-none text-white">
                    x{visits}
                  </span>
                )}
                <div className="flex items-center justify-between gap-1">
                  <Icon className={`h-3.5 w-3.5 shrink-0 ${iconTone}`} />
                  <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${dotTone}`} />
                </div>
                <div className="mt-1.5 truncate text-[11px] font-medium leading-tight">
                  {node.label}
                </div>
                <div className="tabular-nums mt-0.5 truncate font-mono text-[10px] opacity-70">
                  {trace ? `${trace.duration_ms.toFixed(0)} ms` : "—"}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {traces.length > 0 && (
        <div className="border-t border-line bg-code-bg px-4 py-2.5">
          <div className="max-h-32 space-y-1 overflow-y-auto font-mono text-[11px]">
            {traces.map((t, idx) => (
              <div key={`${t.node}-${idx}`} className="flex items-baseline gap-2.5">
                <span className="tabular-nums w-14 shrink-0 text-right text-zinc-500">
                  {t.duration_ms.toFixed(0)} ms
                </span>
                <span
                  className={`shrink-0 ${
                    t.status === "blocked"
                      ? "text-red-400"
                      : t.status === "retried"
                      ? "text-amber-300"
                      : t.status === "ok"
                      ? "text-emerald-400"
                      : "text-zinc-400"
                  }`}
                >
                  {t.node}
                </span>
                <span className="truncate text-zinc-300">{t.detail}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
