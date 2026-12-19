"use client";

import { ArrowRight, Cpu, Database, Layers, ShieldCheck } from "lucide-react";
import type { GraphTopology, HealthStatus } from "@/lib/types";

interface Props {
  health: HealthStatus | null;
  topology: GraphTopology | null;
}

const KIND_DOT: Record<string, string> = {
  reasoning: "bg-zinc-900",
  generation: "bg-teal-700",
  guardrail: "bg-red-600",
  execution: "bg-emerald-600",
  recovery: "bg-amber-600",
  analysis: "bg-stone-500",
  output: "bg-zinc-400",
};

export function ArchitectureView({ health, topology }: Props) {
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 overflow-hidden rounded-lg border border-line bg-surface md:grid-cols-4 md:divide-x md:divide-line">
        <HealthCell
          icon={Database}
          title="PostgreSQL"
          value={health?.database || "offline"}
          ok={health?.database === "healthy"}
        />
        <HealthCell
          icon={Layers}
          title="Vector store"
          value={health?.vector_store?.mode || "unavailable"}
          sub={`${health?.vector_store?.points_count ?? 0} indexed points`}
          ok={Boolean(health?.vector_store?.mode)}
        />
        <HealthCell
          icon={ShieldCheck}
          title="SQL guardrail"
          value={health?.sql_guardrail_engine || "unknown"}
          sub="AST read-only inspection"
          ok={health?.sql_guardrail_engine === "sqlglot_ast"}
        />
        <HealthCell
          icon={Cpu}
          title="Structured planner"
          value={health?.pydantic_ai_available ? "PydanticAI active" : "LangChain fallback"}
          sub={`Audit: ${health?.audit_store || "—"}`}
          ok={Boolean(health?.pydantic_ai_available)}
        />
      </div>

      <section className="rounded-lg border border-line bg-surface p-5">
        <h2 className="text-sm font-semibold text-ink">Pipeline topology</h2>
        <p className="mt-1 max-w-2xl text-xs leading-relaxed text-ink-secondary">
          Queries pass through deterministic intent screening, vector retrieval over table schemas
          and governed KPIs, typed query planning, AST safety verification, and a bounded
          three-retry self-correction loop before results are persisted to the audit store.
        </p>

        <div className="mt-4 grid gap-2.5 md:grid-cols-3">
          {(topology?.nodes || []).map((n) => (
            <div key={n.id} className="rounded-md border border-line bg-panel/40 p-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span
                    className={`h-2 w-2 rounded-full ${KIND_DOT[n.kind] || KIND_DOT.output}`}
                  />
                  <span className="text-xs font-semibold text-ink">{n.label}</span>
                </div>
                <span className="rounded border border-line bg-surface px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
                  {n.kind}
                </span>
              </div>
              <div className="mt-1.5 font-mono text-[11px] text-ink-secondary">{n.id}</div>
              <div className="mt-1 text-[11px] leading-snug text-ink-muted">{n.role}</div>
            </div>
          ))}
        </div>

        {topology && topology.edges.length > 0 && (
          <div className="mt-5 border-t border-line pt-4">
            <h3 className="mb-2.5 text-xs font-medium text-ink">
              Conditional transitions &amp; retry edges
            </h3>
            <div className="grid gap-1.5 md:grid-cols-2">
              {topology.edges.map((e, i) => (
                <div
                  key={i}
                  className="flex items-center gap-2 rounded-md border border-line bg-canvas px-3 py-1.5 font-mono text-[11px]"
                >
                  <span className="text-ink">{e.source}</span>
                  <ArrowRight className="h-3 w-3 shrink-0 text-ink-muted" />
                  <span className="text-tealbrand">{e.target}</span>
                  {e.label && (
                    <span className="ml-auto rounded border border-line bg-surface px-1.5 py-0.5 text-[10px] text-ink-muted">
                      {e.label}
                    </span>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </section>
    </div>
  );
}

function HealthCell({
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
    <div className="border-b border-line px-4 py-3.5 md:border-b-0">
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ink-muted">
          <Icon className="h-3.5 w-3.5" />
          {title}
        </span>
        <span className={`h-2 w-2 rounded-full ${ok ? "bg-emerald-600" : "bg-amber-500"}`} />
      </div>
      <div className="mt-1.5 font-mono text-sm font-semibold text-ink">{value}</div>
      {sub && <div className="mt-0.5 font-mono text-[10px] text-ink-muted">{sub}</div>}
    </div>
  );
}
