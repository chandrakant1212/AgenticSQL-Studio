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
    <div className="rounded-xl border border-border bg-surface p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            SQL &amp; Self-Correction Trace
          </span>
          {guardrailBlocked ? (
            <span className="inline-flex items-center gap-1 rounded-full border border-rose-500/40 bg-rose-500/10 px-2 py-0.5 text-[11px] font-medium text-rose-300">
              <ShieldAlert className="h-3 w-3" />
              BLOCKED · {guardrail.blocked_rule || "safety_policy"}
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/40 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
              <ShieldCheck className="h-3 w-3" />
              READ-ONLY · {guardrail.engine || "sqlglot_ast"}
            </span>
          )}
          {attempts.length > 1 && (
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-300">
              <RefreshCw className="h-3 w-3" />
              Auto-repaired ({attempts.length} attempts)
            </span>
          )}
        </div>

        {sql && (
          <button
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-panel px-2.5 py-1 text-[11px] text-slate-300 hover:border-sky-500/50 hover:text-sky-300"
          >
            {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
            {copied ? "Copied" : "Copy SQL"}
          </button>
        )}
      </div>

      {sql && (
        <pre className="overflow-x-auto rounded-lg border border-border/70 bg-canvas p-3 font-mono text-xs leading-relaxed text-sky-200">
          {sql}
        </pre>
      )}

      {explanation && (
        <p className="mt-2.5 text-xs leading-relaxed text-slate-400">{explanation}</p>
      )}

      {attempts.length > 1 && (
        <div className="mt-4 space-y-2 border-t border-border/70 pt-3">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-amber-400">
            Retry History &amp; Diff
          </div>
          {attempts.map((a) => (
            <div
              key={a.attempt}
              className={`rounded-lg border p-2.5 font-mono text-[11px] ${
                a.execution_error || !a.validator_passed
                  ? "border-rose-500/30 bg-rose-500/5"
                  : "border-emerald-500/30 bg-emerald-500/5"
              }`}
            >
              <div className="mb-1 flex items-center justify-between text-[10px]">
                <span className="font-semibold text-slate-200">Attempt #{a.attempt}</span>
                <span className="text-slate-400">
                  {a.validator_passed ? "AST ok" : `AST blocked: ${a.blocked_rule}`}
                  {a.execution_time_ms !== null ? ` · ${a.execution_time_ms.toFixed(1)} ms` : ""}
                  {a.row_count !== null ? ` · ${a.row_count} rows` : ""}
                </span>
              </div>
              <pre className="overflow-x-auto whitespace-pre-wrap text-slate-300">{a.sql}</pre>
              {a.execution_error && (
                <div className="mt-1.5 text-rose-300">Error: {a.execution_error}</div>
              )}
              {a.error_analysis && (
                <div className="mt-1 text-amber-300">Diagnosis: {a.error_analysis}</div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
