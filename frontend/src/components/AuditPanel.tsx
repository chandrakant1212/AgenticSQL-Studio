"use client";

import { useState } from "react";
import { RefreshCw, ShieldAlert, ShieldCheck, X, Zap } from "lucide-react";
import type { AuditStats, AuditTrace } from "@/lib/types";

interface Props {
  stats: AuditStats | null;
  traces: AuditTrace[];
  onRefresh: () => void;
}

const STATUS_BADGE: Record<string, string> = {
  success: "bg-emerald-50 text-emerald-700 border-emerald-200",
  corrected: "bg-amber-50 text-amber-800 border-amber-200",
  blocked: "bg-red-50 text-red-700 border-red-200",
  out_of_scope: "bg-stone-100 text-stone-700 border-stone-200",
  failed: "bg-red-50 text-red-700 border-red-200",
  error: "bg-red-50 text-red-700 border-red-200",
};

export function AuditPanel({ stats, traces, onRefresh }: Props) {
  const [selected, setSelected] = useState<AuditTrace | null>(null);

  return (
    <div className="space-y-4">
      {stats && (
        <div className="grid grid-cols-2 overflow-hidden rounded-lg border border-line bg-surface md:grid-cols-5 md:divide-x md:divide-line">
          <StatCell label="Total runs" value={String(stats.total_runs)} sub={stats.backend} />
          <StatCell label="Success rate" value={`${stats.success_rate}%`} tone="emerald" />
          <StatCell label="Self-corrected" value={String(stats.self_corrected_runs)} tone="amber" />
          <StatCell label="Guardrail blocks" value={String(stats.guardrail_blocks)} tone="red" />
          <StatCell
            label="Fast-path routed"
            value={String(stats.fast_path_runs)}
            sub={`${stats.avg_latency_ms} ms avg`}
          />
        </div>
      )}

      <div className="overflow-hidden rounded-lg border border-line bg-surface">
        <div className="flex items-center justify-between border-b border-line px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-ink">Execution audit log</h2>
            <p className="mt-0.5 text-xs text-ink-muted">
              Persisted routing decisions, KPI matches, SQL attempts, AST verdicts, and timings.
            </p>
          </div>
          <button
            onClick={onRefresh}
            className="inline-flex items-center gap-1.5 rounded-md border border-line bg-surface px-2.5 py-1.5 text-xs font-medium text-ink-secondary transition hover:border-line-strong hover:text-ink"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-line bg-panel text-[11px] font-medium text-ink-muted">
              <tr>
                <th className="px-4 py-2.5">Trace ID</th>
                <th className="px-4 py-2.5">Question</th>
                <th className="px-4 py-2.5">Route</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5 text-right">Retries</th>
                <th className="px-4 py-2.5 text-right">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {traces.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-xs text-ink-muted">
                    No executions recorded yet. Run a query in the Workbench tab to populate traces.
                  </td>
                </tr>
              ) : (
                traces.map((t) => {
                  const isSelected = selected?.trace_id === t.trace_id;
                  return (
                    <tr
                      key={t.trace_id}
                      onClick={() => setSelected(isSelected ? null : t)}
                      className={`cursor-pointer transition-colors ${
                        isSelected ? "bg-panel" : "hover:bg-panel/60"
                      }`}
                    >
                      <td className="whitespace-nowrap px-4 py-2.5 font-mono text-[11px] text-ink-secondary">
                        {t.trace_id}
                      </td>
                      <td className="max-w-md truncate px-4 py-2.5 font-medium text-ink">
                        {t.question}
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5 font-mono text-[11px] text-ink-secondary">
                        <span className="inline-flex items-center gap-1">
                          {t.routing_path.startsWith("fast_path") && (
                            <Zap className="h-3 w-3 text-amber-600" />
                          )}
                          {t.routing_path}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-4 py-2.5">
                        <span
                          className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                            STATUS_BADGE[t.status] || STATUS_BADGE.out_of_scope
                          }`}
                        >
                          {t.guardrail_blocked ? (
                            <ShieldAlert className="h-2.5 w-2.5" />
                          ) : t.status === "success" || t.status === "corrected" ? (
                            <ShieldCheck className="h-2.5 w-2.5" />
                          ) : null}
                          {t.status.replace(/_/g, " ")}
                        </span>
                      </td>
                      <td className="tabular-nums whitespace-nowrap px-4 py-2.5 text-right font-mono text-ink-secondary">
                        {t.retry_count}
                      </td>
                      <td className="tabular-nums whitespace-nowrap px-4 py-2.5 text-right font-mono text-ink-secondary">
                        {t.total_latency_ms.toFixed(0)} ms
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selected && (
        <div className="overflow-hidden rounded-lg border border-line-strong bg-surface">
          <div className="flex items-center justify-between border-b border-line bg-panel/60 px-4 py-2.5">
            <span className="font-mono text-xs font-medium text-ink">
              Trace {selected.trace_id}
            </span>
            <button
              onClick={() => setSelected(null)}
              className="rounded p-1 text-ink-muted transition hover:bg-panel hover:text-ink"
              aria-label="Close trace detail"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="space-y-4 p-4">
            <p className="text-sm text-ink">{selected.question}</p>
            {selected.final_sql && (
              <pre className="overflow-x-auto rounded-md bg-code-bg p-3 font-mono text-[12px] text-zinc-100">
                {selected.final_sql}
              </pre>
            )}
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <div className="mb-2 text-[11px] font-medium text-ink-secondary">
                  Node timeline
                </div>
                <div className="divide-y divide-line overflow-hidden rounded-md border border-line font-mono text-[11px]">
                  {selected.node_traces.map((n, i) => (
                    <div key={i} className="flex items-center justify-between px-3 py-1.5">
                      <span className="text-ink">{n.node}</span>
                      <span className="tabular-nums text-ink-muted">
                        {n.status} · {n.duration_ms.toFixed(0)} ms
                      </span>
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <div className="mb-2 text-[11px] font-medium text-ink-secondary">
                  Guardrail verdict
                </div>
                <pre className="overflow-x-auto rounded-md bg-code-bg p-3 font-mono text-[10.5px] text-zinc-300">
                  {JSON.stringify(selected.guardrail, null, 2)}
                </pre>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function StatCell({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "emerald" | "amber" | "red";
}) {
  const color =
    tone === "emerald"
      ? "text-emerald-700"
      : tone === "amber"
      ? "text-amber-700"
      : tone === "red"
      ? "text-red-700"
      : "text-ink";
  return (
    <div className="border-b border-line px-4 py-3.5 md:border-b-0">
      <div className="text-[11px] font-medium text-ink-muted">{label}</div>
      <div className={`tabular-nums mt-1 font-mono text-2xl font-semibold tracking-tight ${color}`}>
        {value}
      </div>
      {sub && <div className="mt-0.5 truncate font-mono text-[10px] text-ink-muted">{sub}</div>}
    </div>
  );
}
