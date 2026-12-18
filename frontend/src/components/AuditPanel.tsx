"use client";

import { useState } from "react";
import { RefreshCw, ShieldAlert, ShieldCheck, Zap } from "lucide-react";
import type { AuditStats, AuditTrace } from "@/lib/types";

interface Props {
  stats: AuditStats | null;
  traces: AuditTrace[];
  onRefresh: () => void;
}

const STATUS_BADGE: Record<string, string> = {
  success: "bg-emerald-500/10 text-emerald-300 border-emerald-500/40",
  corrected: "bg-amber-500/10 text-amber-300 border-amber-500/40",
  blocked: "bg-rose-500/10 text-rose-300 border-rose-500/40",
  out_of_scope: "bg-slate-700/40 text-slate-300 border-slate-600/60",
  failed: "bg-rose-500/10 text-rose-300 border-rose-500/40",
  error: "bg-rose-500/10 text-rose-300 border-rose-500/40",
};

export function AuditPanel({ stats, traces, onRefresh }: Props) {
  const [selected, setSelected] = useState<AuditTrace | null>(null);

  return (
    <div className="space-y-4">
      {stats && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          <StatCard label="Total Runs" value={String(stats.total_runs)} sub={stats.backend} />
          <StatCard label="Success Rate" value={`${stats.success_rate}%`} tone="emerald" />
          <StatCard label="Self-Corrected" value={String(stats.self_corrected_runs)} tone="amber" />
          <StatCard label="Guardrail Blocks" value={String(stats.guardrail_blocks)} tone="rose" />
          <StatCard label="Fast-Path Routed" value={String(stats.fast_path_runs)} sub={`${stats.avg_latency_ms}ms avg`} />
        </div>
      )}

      <div className="rounded-xl border border-border bg-surface">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">Immutable Agent Audit Trail</h3>
            <p className="text-xs text-slate-400">
              Every routing decision, KPI match, SQL attempt, AST verdict, and node latency.
            </p>
          </div>
          <button
            onClick={onRefresh}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-panel px-3 py-1.5 text-xs text-slate-300 hover:border-sky-500/50 hover:text-sky-300"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-panel/60 text-[11px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Trace</th>
                <th className="px-4 py-2.5">Question</th>
                <th className="px-4 py-2.5">Route</th>
                <th className="px-4 py-2.5">Status</th>
                <th className="px-4 py-2.5">Retries</th>
                <th className="px-4 py-2.5">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/60">
              {traces.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No runs logged yet. Execute a query in the Analyst tab to populate audit traces.
                  </td>
                </tr>
              ) : (
                traces.map((t) => (
                  <tr
                    key={t.trace_id}
                    onClick={() => setSelected(selected?.trace_id === t.trace_id ? null : t)}
                    className="cursor-pointer transition hover:bg-panel/60"
                  >
                    <td className="px-4 py-2.5 font-mono text-[11px] text-sky-400">{t.trace_id}</td>
                    <td className="max-w-md truncate px-4 py-2.5 text-slate-200">{t.question}</td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-slate-400">
                      <span className="inline-flex items-center gap-1">
                        {t.routing_path.startsWith("fast_path") && <Zap className="h-3 w-3 text-amber-400" />}
                        {t.routing_path}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                          STATUS_BADGE[t.status] || STATUS_BADGE.out_of_scope
                        }`}
                      >
                        {t.guardrail_blocked ? (
                          <ShieldAlert className="h-2.5 w-2.5" />
                        ) : t.status === "success" || t.status === "corrected" ? (
                          <ShieldCheck className="h-2.5 w-2.5" />
                        ) : null}
                        {t.status}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-300">{t.retry_count}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-300">{t.total_latency_ms.toFixed(0)} ms</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selected && (
        <div className="rounded-xl border border-sky-500/40 bg-surface p-4">
          <div className="mb-2 flex items-center justify-between">
            <span className="font-mono text-xs font-semibold text-sky-300">
              Trace Detail · {selected.trace_id}
            </span>
            <button onClick={() => setSelected(null)} className="text-xs text-slate-400 hover:text-slate-200">
              Close
            </button>
          </div>
          <p className="mb-3 text-xs text-slate-300">{selected.question}</p>
          {selected.final_sql && (
            <pre className="mb-3 overflow-x-auto rounded-lg border border-border bg-canvas p-3 font-mono text-[11px] text-sky-200">
              {selected.final_sql}
            </pre>
          )}
          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Node Timeline
              </div>
              <div className="space-y-1 font-mono text-[11px]">
                {selected.node_traces.map((n, i) => (
                  <div key={i} className="flex justify-between rounded bg-panel/60 px-2 py-1">
                    <span className="text-slate-200">{n.node}</span>
                    <span className="text-slate-400">
                      {n.status} · {n.duration_ms.toFixed(0)} ms
                    </span>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Guardrail Verdict
              </div>
              <pre className="overflow-x-auto rounded bg-canvas p-2 font-mono text-[10px] text-slate-300">
                {JSON.stringify(selected.guardrail, null, 2)}
              </pre>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function StatCard({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "emerald" | "amber" | "rose";
}) {
  const color =
    tone === "emerald"
      ? "text-emerald-300"
      : tone === "amber"
      ? "text-amber-300"
      : tone === "rose"
      ? "text-rose-300"
      : "text-slate-100";
  return (
    <div className="rounded-xl border border-border bg-surface p-3.5">
      <div className="text-[11px] uppercase tracking-wider text-slate-400">{label}</div>
      <div className={`mt-1 font-mono text-2xl font-semibold ${color}`}>{value}</div>
      {sub && <div className="mt-0.5 truncate font-mono text-[10px] text-slate-500">{sub}</div>}
    </div>
  );
}
