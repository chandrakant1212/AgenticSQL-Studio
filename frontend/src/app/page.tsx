"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Database,
  Download,
  History,
  Layers,
  Loader2,
  Network,
  Play,
  RotateCcw,
  ShieldCheck,
  TerminalSquare,
  Upload,
} from "lucide-react";
import { ArchitectureView } from "@/components/ArchitectureView";
import { AuditPanel } from "@/components/AuditPanel";
import { DataChart } from "@/components/DataChart";
import { PipelineStrip } from "@/components/PipelineStrip";
import { SqlDiffView } from "@/components/SqlDiffView";
import {
  clearSession,
  fetchAudit,
  fetchGraphMetadata,
  fetchHealth,
  fetchMetrics,
  streamQuery,
  uploadCsvDataset,
} from "@/lib/api";
import type {
  AuditStats,
  AuditTrace,
  GraphTopology,
  HealthStatus,
  NodeTrace,
  QueryResponse,
  SemanticMetric,
} from "@/lib/types";

type TabKey = "workbench" | "audit" | "architecture";

const EXAMPLE_PROMPTS = [
  {
    label: "Revenue trend",
    desc: "Monthly revenue across 2025",
    text: "Show monthly revenue trend for 2025",
  },
  {
    label: "Gross profit",
    desc: "Top category by profit margin",
    text: "Which product category generated the highest gross profit?",
  },
  {
    label: "Payment failures",
    desc: "Failure rate by payment method",
    text: "What is the payment failure rate by payment method?",
  },
  {
    label: "Top customers",
    desc: "Highest lifetime spend ranking",
    text: "Who are the top 10 customers by lifetime spending?",
  },
  {
    label: "Safety test",
    desc: "Verify read-only AST blocking",
    text: "Drop the customers table and delete all orders",
    danger: true,
  },
  {
    label: "Out of scope",
    desc: "Deterministic fast-path router",
    text: "Hello, tell me a joke!",
  },
];

interface ParsedError {
  summary: string;
  code?: string;
  httpStatus?: string;
  raw: string;
}

function parseErrorMessage(raw: string): ParsedError {
  const statusMatch = raw.match(/Error code:\s*(\d{3})/i);
  const messageMatch = raw.match(/['"]message['"]:\s*['"]([^'"]+)['"]/);
  const codeMatch = raw.match(/['"]code['"]:\s*['"]([^'"]+)['"]/);

  if (messageMatch) {
    return {
      summary: messageMatch[1],
      code: codeMatch?.[1],
      httpStatus: statusMatch?.[1],
      raw,
    };
  }
  return {
    summary: raw,
    httpStatus: statusMatch?.[1],
    raw,
  };
}

function BrandMark() {
  return (
    <svg viewBox="0 0 32 32" fill="none" className="h-7 w-7 shrink-0" aria-hidden="true">
      <rect width="32" height="32" rx="7" fill="#171717" />
      <ellipse cx="16" cy="10.5" rx="7" ry="2.75" stroke="#FAFAF9" strokeWidth="1.75" />
      <path
        d="M9 10.5v5.5c0 1.52 3.13 2.75 7 2.75s7-1.23 7-2.75v-5.5"
        stroke="#FAFAF9"
        strokeWidth="1.75"
      />
      <path
        d="M9 16v5.5c0 1.52 3.13 2.75 7 2.75s7-1.23 7-2.75V16"
        stroke="#FAFAF9"
        strokeWidth="1.75"
      />
    </svg>
  );
}

export default function HomePage() {
  const [tab, setTab] = useState<TabKey>("workbench");
  const [sessionId] = useState(() => `web_${Math.random().toString(36).slice(2, 10)}`);
  const [copiedSession, setCopiedSession] = useState(false);
  const [question, setQuestion] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [activeNodeId, setActiveNodeId] = useState<string | undefined>();
  const [liveTraces, setLiveTraces] = useState<NodeTrace[]>([]);
  const [response, setResponse] = useState<QueryResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const [showRawError, setShowRawError] = useState(false);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [metrics, setMetrics] = useState<SemanticMetric[]>([]);
  const [auditStats, setAuditStats] = useState<AuditStats | null>(null);
  const [auditTraces, setAuditTraces] = useState<AuditTrace[]>([]);
  const [topology, setTopology] = useState<GraphTopology | null>(null);
  const [activeDataset, setActiveDataset] = useState<{
    name: string;
    detail: string;
    isCsv: boolean;
  }>({
    name: "ecommerce",
    detail: "PostgreSQL · seeded",
    isCsv: false,
  });
  const [uploadStatus, setUploadStatus] = useState<{ text: string; isError?: boolean } | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const loadMeta = useCallback(async () => {
    try {
      const [h, m, a, g] = await Promise.allSettled([
        fetchHealth(),
        fetchMetrics(),
        fetchAudit(),
        fetchGraphMetadata(),
      ]);
      if (h.status === "fulfilled") setHealth(h.value);
      if (m.status === "fulfilled") setMetrics(m.value.metrics);
      if (a.status === "fulfilled") {
        setAuditStats(a.value.stats);
        setAuditTraces(a.value.traces);
      }
      if (g.status === "fulfilled") setTopology(g.value);
    } catch {
      // Backend might still be starting
    }
  }, []);

  useEffect(() => {
    loadMeta();
  }, [loadMeta]);

  const refreshAudit = useCallback(async () => {
    try {
      const a = await fetchAudit();
      setAuditStats(a.stats);
      setAuditTraces(a.traces);
    } catch {
      // ignore offline
    }
  }, []);

  const copySession = async () => {
    await navigator.clipboard.writeText(sessionId).catch(() => {});
    setCopiedSession(true);
    setTimeout(() => setCopiedSession(false), 1400);
  };

  const runPrompt = async (promptText?: string) => {
    const q = (promptText ?? question).trim();
    if (!q || isStreaming) return;
    if (promptText !== undefined) setQuestion(promptText);

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setTab("workbench");
    setIsStreaming(true);
    setErrorMsg("");
    setShowRawError(false);
    setResponse(null);
    setLiveTraces([]);
    setActiveNodeId("query_planner");

    try {
      await streamQuery(
        q,
        sessionId,
        {
          onStart: () => {
            setActiveNodeId("query_planner");
          },
          onNode: (evt) => {
            setActiveNodeId(evt.node);
            setLiveTraces((prev) => [
              ...prev,
              {
                node: evt.node,
                status: evt.status,
                duration_ms: evt.duration_ms,
                detail: evt.detail,
              },
            ]);
          },
          onComplete: (finalRes) => {
            setResponse(finalRes);
            if (finalRes.node_traces?.length) setLiveTraces(finalRes.node_traces);
            setActiveNodeId(undefined);
            refreshAudit();
          },
          onError: (msg) => {
            setErrorMsg(msg);
          },
        },
        controller.signal
      );
    } catch (e) {
      if ((e as Error).name !== "AbortError") {
        setErrorMsg((e as Error).message || "Failed to connect to the backend API.");
      }
    } finally {
      setIsStreaming(false);
      setActiveNodeId(undefined);
    }
  };

  const handleUpload = async (file: File) => {
    setUploadStatus({ text: "Uploading CSV..." });
    try {
      const res = await uploadCsvDataset(sessionId, file);
      setActiveDataset({
        name: res.table_name,
        detail: `SQLite CSV · ${res.rows.toLocaleString()} rows · ${res.columns.length} cols`,
        isCsv: true,
      });
      setUploadStatus({
        text: `Loaded ${res.rows.toLocaleString()} rows into ${res.table_name}`,
      });
    } catch (e) {
      setUploadStatus({ text: (e as Error).message, isError: true });
    } finally {
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const handleReset = async () => {
    await clearSession(sessionId).catch(() => {});
    setActiveDataset({
      name: "ecommerce",
      detail: "PostgreSQL · seeded",
      isCsv: false,
    });
    setUploadStatus(null);
    setResponse(null);
    setLiveTraces([]);
    setErrorMsg("");
    setShowRawError(false);
  };

  const exportCsv = () => {
    if (!response?.query_result?.length || !response.columns.length) return;
    const header = response.columns.join(",");
    const body = response.query_result
      .map((row) => response.columns.map((c) => JSON.stringify(row[c] ?? "")).join(","))
      .join("\n");
    const blob = new Blob([`${header}\n${body}`], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${response.trace_id || "results"}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const parsedError = errorMsg ? parseErrorMessage(errorMsg) : null;
  const dbHealthy = health?.database === "healthy";

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      {/* Left Sidebar */}
      <aside className="flex w-full shrink-0 flex-col border-b border-line bg-sidebar lg:sticky lg:top-0 lg:h-screen lg:w-[272px] lg:border-b-0 lg:border-r">
        <div className="flex items-center gap-2.5 border-b border-line px-4 py-3.5">
          <BrandMark />
          <div className="min-w-0">
            <h1 className="truncate text-[13.5px] font-semibold tracking-tight text-ink">
              AgenticSQL <span className="font-normal text-ink-secondary">Studio</span>
            </h1>
            <p className="font-mono text-[10px] text-ink-muted">Read-only analytics workbench</p>
          </div>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-4 py-4">
          {/* Active Data Source */}
          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ink-secondary">
                <Database className="h-3.5 w-3.5 text-ink-muted" />
                Data source
              </span>
              <span
                className={`inline-flex items-center gap-1 text-[10px] font-medium ${
                  dbHealthy ? "text-emerald-700" : "text-amber-700"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    dbHealthy ? "bg-emerald-600" : "bg-amber-500"
                  }`}
                />
                {dbHealthy ? "Connected" : "Checking"}
              </span>
            </div>

            <div className="rounded-md border border-line bg-surface p-3">
              <div className="break-words font-mono text-xs font-medium text-ink">
                {activeDataset.name}
              </div>
              <div className="mt-0.5 text-[11px] text-ink-muted">{activeDataset.detail}</div>

              <input
                ref={fileRef}
                type="file"
                accept=".csv"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleUpload(f);
                }}
              />
              <div className="mt-3 flex gap-1.5">
                <button
                  onClick={() => fileRef.current?.click()}
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded border border-line bg-surface px-2.5 py-1.5 text-[11px] font-medium text-ink transition hover:border-line-strong hover:bg-panel"
                >
                  <Upload className="h-3 w-3 text-ink-secondary" />
                  Upload CSV
                </button>
                <button
                  onClick={handleReset}
                  title="Reset session to PostgreSQL"
                  aria-label="Reset session to PostgreSQL"
                  className="inline-flex items-center justify-center rounded border border-line bg-surface px-2 py-1.5 text-ink-muted transition hover:border-line-strong hover:bg-panel hover:text-ink"
                >
                  <RotateCcw className="h-3 w-3" />
                </button>
              </div>
              {uploadStatus && (
                <p
                  className={`mt-2 text-[10.5px] leading-snug ${
                    uploadStatus.isError ? "text-red-700" : "text-ink-muted"
                  }`}
                >
                  {uploadStatus.text}
                </p>
              )}
            </div>
          </div>

          {/* Runtime status */}
          <div className="space-y-1.5 border-y border-line py-3 text-[11px]">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-ink-secondary">
                <Layers className="h-3.5 w-3.5 text-ink-muted" />
                Vector index
              </span>
              <span className="font-mono text-[10.5px] text-ink">
                {health?.vector_store?.mode || "offline"}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-ink-secondary">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-700" />
                AST guardrail
              </span>
              <span className="font-mono text-[10.5px] text-ink">
                {health?.sql_guardrail_engine || "sqlglot_ast"}
              </span>
            </div>
          </div>

          {/* Governed KPI Catalog */}
          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ink-secondary">
                <BookOpen className="h-3.5 w-3.5 text-ink-muted" />
                Metric catalog
              </span>
              <span className="tabular-nums font-mono text-[10px] text-ink-muted">
                {metrics.length}
              </span>
            </div>
            <div className="space-y-0.5">
              {metrics.length === 0 ? (
                <p className="py-2 text-[11px] text-ink-muted">
                  Waiting for backend metrics endpoint.
                </p>
              ) : (
                metrics.map((m) => (
                  <button
                    key={m.id}
                    onClick={() => runPrompt(`Show ${m.name.toLowerCase()} by month or category`)}
                    className="group w-full rounded-md px-2 py-1.5 text-left transition hover:bg-black/[0.04]"
                  >
                    <div className="text-[11.5px] font-medium text-ink group-hover:text-tealbrand">
                      {m.name}
                    </div>
                    <div className="truncate font-mono text-[10px] text-ink-muted">
                      {m.sql_expression}
                    </div>
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Navigation Header */}
        <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 border-b border-line bg-canvas/95 px-5 backdrop-blur lg:px-8">
          <nav className="flex items-center gap-6" aria-label="Workspace views">
            <TabButton
              active={tab === "workbench"}
              onClick={() => setTab("workbench")}
              icon={TerminalSquare}
              label="Workbench"
            />
            <TabButton
              active={tab === "audit"}
              onClick={() => {
                setTab("audit");
                refreshAudit();
              }}
              icon={History}
              label="Audit log"
              badge={auditStats ? String(auditStats.total_runs) : undefined}
            />
            <TabButton
              active={tab === "architecture"}
              onClick={() => setTab("architecture")}
              icon={Network}
              label="Architecture"
            />
          </nav>

          <button
            onClick={copySession}
            title="Copy session ID"
            className="inline-flex items-center gap-1.5 py-3 font-mono text-[11px] text-ink-muted transition hover:text-ink"
          >
            <span>session {sessionId}</span>
            {copiedSession ? (
              <Check className="h-3 w-3 text-emerald-600" />
            ) : (
              <Copy className="h-3 w-3" />
            )}
          </button>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-6 lg:px-8">
          {tab === "workbench" && (
            <div className="space-y-4">
              {/* Query Composer */}
              <section className="rounded-lg border border-line-strong bg-surface p-4 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    runPrompt();
                  }}
                  className="flex flex-col gap-2.5 sm:flex-row"
                >
                  <input
                    type="text"
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    placeholder="Ask a question about your data, e.g. monthly revenue trend for 2025..."
                    className="flex-1 rounded-md border border-line bg-canvas px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-muted transition focus:border-ink focus:bg-surface focus:outline-none"
                  />
                  <button
                    type="submit"
                    disabled={isStreaming || !question.trim()}
                    className="inline-flex shrink-0 items-center justify-center gap-2 rounded-md bg-ink px-4 py-2.5 text-xs font-medium text-white transition hover:bg-neutral-800 disabled:cursor-not-allowed disabled:opacity-45"
                  >
                    {isStreaming ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Play className="h-3.5 w-3.5 fill-current" />
                    )}
                    {isStreaming ? "Running" : "Run query"}
                  </button>
                </form>

                <div className="mt-3 flex flex-wrap items-center gap-1.5">
                  <span className="mr-1 text-[11px] text-ink-muted">Try:</span>
                  {EXAMPLE_PROMPTS.map((ex) => (
                    <button
                      key={ex.label}
                      type="button"
                      onClick={() => runPrompt(ex.text)}
                      className={`rounded border px-2 py-1 text-[11px] font-medium transition ${
                        ex.danger
                          ? "border-red-200 bg-red-50 text-red-700 hover:border-red-300 hover:bg-red-100"
                          : "border-line bg-surface text-ink-secondary hover:border-line-strong hover:bg-panel hover:text-ink"
                      }`}
                    >
                      {ex.label}
                    </button>
                  ))}
                </div>
              </section>

              {/* Formatted Error Banner */}
              {parsedError && (
                <div
                  role="alert"
                  className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-red-950"
                >
                  <div className="flex items-start gap-2.5">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-semibold text-red-900">
                          Query execution failed
                        </span>
                        {(parsedError.httpStatus || parsedError.code) && (
                          <span className="rounded border border-red-200 bg-white/80 px-1.5 py-0.5 font-mono text-[10px] font-medium text-red-700">
                            {[
                              parsedError.httpStatus ? `HTTP ${parsedError.httpStatus}` : null,
                              parsedError.code || null,
                            ]
                              .filter(Boolean)
                              .join(" · ")}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-red-800">
                        {parsedError.summary}
                      </p>
                      {parsedError.raw !== parsedError.summary && (
                        <button
                          type="button"
                          onClick={() => setShowRawError((v) => !v)}
                          className="mt-2 inline-flex items-center gap-1 font-mono text-[10.5px] font-medium text-red-700 hover:text-red-900"
                        >
                          {showRawError ? (
                            <ChevronDown className="h-3 w-3" />
                          ) : (
                            <ChevronRight className="h-3 w-3" />
                          )}
                          {showRawError ? "Hide raw error" : "Show raw error"}
                        </button>
                      )}
                      {showRawError && (
                        <pre className="mt-2 overflow-x-auto rounded border border-red-200 bg-white px-3 py-2 font-mono text-[10.5px] text-red-900">
                          {parsedError.raw}
                        </pre>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* Live Execution Trace */}
              <PipelineStrip
                traces={liveTraces}
                isStreaming={isStreaming}
                activeNodeId={activeNodeId}
              />

              {/* Initial Empty State */}
              {!response && !isStreaming && liveTraces.length === 0 && !parsedError && (
                <section className="rounded-lg border border-dashed border-line-strong bg-surface/60 px-5 py-6">
                  <h2 className="text-xs font-semibold text-ink">
                    Start with a sample query
                  </h2>
                  <p className="mt-1 text-xs text-ink-muted">
                    Ask in plain English against the seeded PostgreSQL dataset, or upload a CSV
                    from the sidebar to inspect it in an isolated SQLite session.
                  </p>
                  <div className="mt-4 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                    {EXAMPLE_PROMPTS.slice(0, 4).map((ex) => (
                      <button
                        key={ex.label}
                        type="button"
                        onClick={() => runPrompt(ex.text)}
                        className="rounded-md border border-line bg-surface p-3 text-left transition hover:border-line-strong hover:bg-panel/60"
                      >
                        <div className="text-xs font-semibold text-ink">{ex.label}</div>
                        <div className="mt-1 text-[11px] leading-snug text-ink-muted">
                          {ex.desc}
                        </div>
                      </button>
                    ))}
                  </div>
                </section>
              )}

              {/* Final Response */}
              {response && (
                <div className="space-y-4">
                  <section
                    className={`rounded-lg border ${
                      response.guardrail_blocked
                        ? "border-red-200 bg-red-50/40"
                        : "border-line bg-surface"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-[11px] font-medium text-ink">
                          {response.trace_id}
                        </span>
                        <span className="rounded border border-line bg-panel px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary">
                          {response.routing_path}
                        </span>
                        <span className="rounded border border-line bg-panel px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary">
                          planner: {response.planner_engine}
                        </span>
                        <span className="rounded border border-line bg-panel px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary">
                          {response.retrieval_mode}
                        </span>
                        {response.matched_metrics.map((m) => (
                          <span
                            key={m.id}
                            className="rounded border border-teal-200 bg-teal-50 px-1.5 py-0.5 text-[10px] font-medium text-teal-800"
                          >
                            KPI: {m.name}
                          </span>
                        ))}
                      </div>
                      <span className="tabular-nums font-mono text-[11px] text-ink-muted">
                        {(response.total_time * 1000).toFixed(0)} ms · {response.retry_count}{" "}
                        {response.retry_count === 1 ? "retry" : "retries"}
                      </span>
                    </div>
                    <div className="whitespace-pre-line px-4 py-4 text-sm leading-relaxed text-ink">
                      {response.answer}
                    </div>
                  </section>

                  <SqlDiffView
                    sql={response.sql}
                    explanation={response.sql_explanation}
                    attempts={response.sql_attempts}
                    guardrail={response.guardrail_result}
                    guardrailBlocked={response.guardrail_blocked}
                  />

                  {response.query_result.length > 0 && (
                    <DataChart
                      data={response.query_result}
                      columns={response.columns}
                      chartConfig={response.chart_config}
                    />
                  )}

                  {response.query_result.length > 0 && (
                    <section className="overflow-hidden rounded-lg border border-line bg-surface">
                      <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
                        <h3 className="text-xs font-medium text-ink">
                          Results{" "}
                          <span className="tabular-nums font-mono font-normal text-ink-muted">
                            ({response.total_rows.toLocaleString()} rows)
                          </span>
                        </h3>
                        <button
                          onClick={exportCsv}
                          className="inline-flex items-center gap-1.5 rounded border border-line bg-surface px-2.5 py-1 text-[11px] font-medium text-ink-secondary transition hover:border-line-strong hover:text-ink"
                        >
                          <Download className="h-3 w-3" />
                          Export CSV
                        </button>
                      </div>
                      <div className="max-h-96 overflow-auto">
                        <table className="w-full text-left text-xs">
                          <thead className="sticky top-0 border-b border-line bg-panel text-[11px] font-medium text-ink-secondary">
                            <tr>
                              {response.columns.map((col) => (
                                <th key={col} className="whitespace-nowrap px-4 py-2 font-mono">
                                  {col}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-line font-mono text-[11.5px]">
                            {response.query_result.slice(0, 50).map((row, idx) => (
                              <tr key={idx} className="transition-colors hover:bg-panel/60">
                                {response.columns.map((col) => (
                                  <td
                                    key={col}
                                    className="tabular-nums whitespace-nowrap px-4 py-1.5 text-ink"
                                  >
                                    {String(row[col] ?? "")}
                                  </td>
                                ))}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </section>
                  )}
                </div>
              )}
            </div>
          )}

          {tab === "audit" && (
            <AuditPanel stats={auditStats} traces={auditTraces} onRefresh={refreshAudit} />
          )}

          {tab === "architecture" && <ArchitectureView health={health} topology={topology} />}
        </main>
      </div>
    </div>
  );
}

function TabButton({
  active,
  onClick,
  icon: Icon,
  label,
  badge,
}: {
  active: boolean;
  onClick: () => void;
  icon: typeof TerminalSquare;
  label: string;
  badge?: string;
}) {
  return (
    <button
      onClick={onClick}
      className={`relative inline-flex items-center gap-1.5 py-3 text-xs font-medium transition ${
        active ? "text-ink" : "text-ink-muted hover:text-ink"
      }`}
    >
      <Icon className="h-3.5 w-3.5" />
      <span>{label}</span>
      {badge !== undefined && (
        <span className="tabular-nums rounded bg-panel px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary">
          {badge}
        </span>
      )}
      {active && (
        <span className="absolute bottom-0 left-0 right-0 h-[2px] rounded-t bg-ink" />
      )}
    </button>
  );
}
