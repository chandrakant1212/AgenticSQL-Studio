"use client";

import { ArrowRight, CheckCircle2, Cpu, Database, ShieldCheck, Layers } from "lucide-react";
import type { GraphTopology, HealthStatus } from "@/lib/types";

interface Props {
  health: HealthStatus | null;
  topology: GraphTopology | null;
}

const KIND_STYLE: Record<string, string> = {
  reasoning: "border-sky-500/40 bg-sky-500/10 text-sky-200",
  generation: "border-indigo-500/40 bg-indigo-500/10 text-indigo-200",
  guardrail: "border-rose-500/40 bg-rose-500/10 text-rose-200",
  execution: "border-emerald-500/40 bg-emerald-500/10 text-emerald-200",
  recovery: "border-amber-500/40 bg-amber-500/10 text-amber-200",
  analysis: "border-teal-500/40 bg-teal-500/10 text-teal-200",
  output: "border-slate-500/40 bg-slate-500/10 text-slate-200",
};

export function ArchitectureView({ health, topology }: Props) {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
        <HealthTile
          icon={Database}
          title="PostgreSQL"
          value={health?.database || "offline"}
          ok={health?.database === "healthy"}
        />
        <HealthTile
          icon={Layers}
          title="Qdrant Vector DB"
          value={health?.vector_store?.mode || "unavailable"}
          sub={`${health?.vector_store?.points_count ?? 0} points indexed`}
          ok={Boolean(health?.vector_store?.mode)}
        />
        <HealthTile
          icon={ShieldCheck}
          title="AST Guardrail"
          value={health?.sql_guardrail_engine || "unknown"}
          sub="Read-only deep walk"
          ok={health?.sql_guardrail_engine === "sqlglot_ast"}
        />
        <HealthTile
          icon={Cpu}
          title="PydanticAI"
          value={health?.pydantic_ai_available ? "active" : "fallback"}
          sub={`Audit: ${health?.audit_store || "—"}`}
          ok={Boolean(health?.pydantic_ai_available)}
        />
      </div>

      <div className="rounded-xl border border-border bg-surface p-5">
        <h3 className="text-sm font-semibold text-slate-100">9-Node Stateful Agent Graph</h3>
        <p className="mt-1 text-xs text-slate-400">
          Every query passes through deterministic fast-path intent screening, Qdrant semantic KPI &amp; schema retrieval,
          PydanticAI typed planning, sqlglot AST verification, and a bounded 3-retry self-correction loop.
        </p>

        <div className="mt-4 grid gap-3 md:grid-cols-3">
          {(topology?.nodes || []).map((n) => (
            <div
              key={n.id}
              className={`rounded-lg border p-3 ${KIND_STYLE[n.kind] || KIND_STYLE.output}`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold">{n.label}</span>
                <span className="rounded bg-canvas/50 px-1.5 py-0.5 font-mono text-[10px] opacity-80">
                  {n.kind}
                </span>
              </div>
              <div className="mt-1 font-mono text-[11px] opacity-90">{n.id}</div>
              <div className="mt-1 text-[11px] opacity-80">{n.role}</div>
            </div>
          ))}
        </div>

        {topology && topology.edges.length > 0 && (
          <div className="mt-5 border-t border-border pt-4">
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Conditional Transitions &amp; Loops
            </div>
            <div className="grid gap-1.5 md:grid-cols-2">
              {topology.edges.map((e, i) => (
                <div
                  key={i}
                  className="flex items-center gap-2 rounded-md border border-border/60 bg-canvas/70 px-2.5 py-1.5 font-mono text-[11px]"
                >
                  <span className="text-slate-200">{e.source}</span>
                  <ArrowRight className="h-3 w-3 text-slate-500" />
                  <span className="text-sky-300">{e.target}</span>
                  {e.label && (
                    <span className="ml-auto rounded bg-panel px-1.5 py-0.5 text-[10px] text-slate-400">
                      {e.label}
                    </span>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function HealthTile({
  icon: Icon,
  title,
  value,
  sub,
  ok,
}: {
  icon: typeof Database;
  title: string;
  value: string;
  sub?: string;
  ok: boolean;
}) {
  return (
    <div className="rounded-xl border border-border bg-surface p-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-xs text-slate-400">
          <Icon className="h-4 w-4 text-sky-400" />
          {title}
        </div>
        <CheckCircle2 className={`h-4 w-4 ${ok ? "text-emerald-400" : "text-amber-400"}`} />
      </div>
      <div className="mt-2 font-mono text-sm font-semibold text-slate-100">{value}</div>
      {sub && <div className="mt-0.5 font-mono text-[10px] text-slate-500">{sub}</div>}
    </div>
  );
}
