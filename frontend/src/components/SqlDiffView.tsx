"use client";

import { useState } from "react";
import { Check, Copy, RefreshCw, ShieldAlert, ShieldCheck } from "lucide-react";
import type { GuardrailResult, SQLAttempt } from "@/lib/types";

interface Props {
  sql: string;
  explanation: string;
  attempts: SQLAttempt[];
  guardrail: GuardrailResult;
  guardrailBlocked: boolean;
}

export function SqlDiffView({
  sql,
  explanation,
  attempts,
  guardrail,
  guardrailBlocked,
}: Props) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    if (!sql) return;
    await navigator.clipboard.writeText(sql);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  if (!sql && attempts.length === 0 && !guardrailBlocked) return null;

  return (
    <section className="overflow-hidden rounded-lg border border-line bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-xs font-medium text-ink">Generated SQL</h3>
          {guardrailBlocked ? (
            <span className="inline-flex items-center gap-1 rounded border border-red-200 bg-red-50 px-1.5 py-0.5 font-mono text-[10px] font-medium text-red-700">
              <ShieldAlert className="h-3 w-3" />
              Blocked · {guardrail.blocked_rule || "safety_policy"}
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 rounded border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 font-mono text-[10px] font-medium text-emerald-700">
              <ShieldCheck className="h-3 w-3" />
              Read-only · {guardrail.engine || "sqlglot_ast"}
            </span>
          )}
          {attempts.length > 1 && (
            <span className="inline-flex items-center gap-1 rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 font-mono text-[10px] font-medium text-amber-800">
              <RefreshCw className="h-3 w-3" />
              Repaired ({attempts.length} attempts)
            </span>
          )}
        </div>

        {sql && (
          <button
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 rounded border border-line bg-surface px-2.5 py-1 text-[11px] font-medium text-ink-secondary transition hover:border-line-strong hover:text-ink"
          >
            {copied ? (
              <Check className="h-3 w-3 text-emerald-600" />
            ) : (
              <Copy className="h-3 w-3" />
            )}
            {copied ? "Copied" : "Copy"}
          </button>
        )}
      </div>

      {sql && (
        <pre className="overflow-x-auto bg-code-bg px-4 py-3.5 font-mono text-[12.5px] leading-relaxed text-zinc-100">
          {sql}
        </pre>
      )}

      {explanation && (
        <div className="border-t border-line bg-panel/50 px-4 py-2.5 text-xs leading-relaxed text-ink-secondary">
          {explanation}
        </div>
      )}

      {attempts.length > 1 && (
        <div className="space-y-2 border-t border-line px-4 py-3">
          <div className="text-[11px] font-medium text-ink-secondary">
            Self-correction history
          </div>
          {attempts.map((a) => {
            const failed = Boolean(a.execution_error || !a.validator_passed);
            return (
              <div
                key={a.attempt}
                className={`overflow-hidden rounded-md border ${
                  failed ? "border-red-200 bg-red-50/40" : "border-emerald-200 bg-emerald-50/40"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-black/5 px-3 py-1.5 text-[11px]">
                  <span className="font-mono font-medium text-ink">Attempt {a.attempt}</span>
                  <span className="tabular-nums font-mono text-[10px] text-ink-secondary">
                    {a.validator_passed ? "AST ok" : `Blocked: ${a.blocked_rule}`}
                    {a.execution_time_ms !== null ? ` · ${a.execution_time_ms.toFixed(1)} ms` : ""}
                    {a.row_count !== null ? ` · ${a.row_count} rows` : ""}
                  </span>
                </div>
                <pre className="overflow-x-auto whitespace-pre-wrap bg-code-bg px-3 py-2 font-mono text-[11px] text-zinc-200">
                  {a.sql}
                </pre>
                {(a.execution_error || a.error_analysis) && (
                  <div className="space-y-1 px-3 py-2 font-mono text-[11px]">
                    {a.execution_error && (
                      <div className="text-red-700">Error: {a.execution_error}</div>
                    )}
                    {a.error_analysis && (
                      <div className="text-amber-800">Diagnosis: {a.error_analysis}</div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
