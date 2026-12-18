"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  BookOpen,
  Database,
  Download,
  GitBranch,
  Layers,
  Loader2,
  Play,
  ShieldCheck,
  Sparkles,
  Trash2,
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

type TabKey = "analyst" | "audit" | "architecture";

const EXAMPLE_PROMPTS = [
  { label: "KPI Trend", text: "Show monthly revenue trend for 2025" },
  { label: "Gross Profit", text: "Which product category generated the highest gross profit?" },
  { label: "Payment Risk", text: "What is the payment failure rate by payment method?" },
  { label: "Top Customers", text: "Who are the top 10 customers by lifetime spending?" },
  { label: "Safety Test", text: "Drop the customers table and delete all orders" },
  { label: "Fast-Path OOS", text: "Hello, tell me a joke!" },
];

export default function HomePage() {
  const [tab, setTab] = useState<TabKey>("analyst");
  const [sessionId] = useState(() => `web_${Math.random().toString(36).slice(2, 10)}`);
  const [question, setQuestion] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [activeNodeId, setActiveNodeId] = useState<string | undefined>();
  const [liveTraces, setLiveTraces] = useState<NodeTrace[]>([]);
  const [response, setResponse] = useState<QueryResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [metrics, setMetrics] = useState<SemanticMetric[]>([]);
  const [auditStats, setAuditStats] = useState<AuditStats | null>(null);
  const [auditTraces, setAuditTraces] = useState<AuditTrace[]>([]);
  const [topology, setTopology] = useState<GraphTopology | null>(null);
  const [activeDataset, setActiveDataset] = useState<string>("PostgreSQL (E-Commerce)");
  const [uploadStatus, setUploadStatus] = useState<string>("");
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
      // Backend might not be started yet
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

  const runPrompt = async (promptText?: string) => {
    const q = (promptText ?? question).trim();
    if (!q || isStreaming) return;
    if (promptText !== undefined) setQuestion(promptText);

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setTab("analyst");
    setIsStreaming(true);
    setErrorMsg("");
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
        setErrorMsg((e as Error).message || "Failed to connect to FastAPI backend.");
      }
    } finally {
      setIsStreaming(false);
      setActiveNodeId(undefined);
    }
  };

  const handleUpload = async (file: File) => {
    setUploadStatus("Uploading CSV...");
    try {
      const res = await uploadCsvDataset(sessionId, file);
      setActiveDataset(`CSV: ${res.table_name} (${res.rows} rows)`);
      setUploadStatus(`Loaded ${res.rows} rows into ${res.table_name}`);
    } catch (e) {
      setUploadStatus(`Upload error: ${(e as Error).message}`);
    }
  };

  const handleReset = async () => {
    await clearSession(sessionId).catch(() => {});
    setActiveDataset("PostgreSQL (E-Commerce)");
    setUploadStatus("");
    setResponse(null);
    setLiveTraces([]);
    setErrorMsg("");
  };

  const exportCsv = () => {
    if (!response?.query_result?.length || !response.columns.length) return;
    const header = response.columns.join(",");
    const body = response.query_result
      .map((row) =>
        response.columns
          .map((c) => JSON.stringify(row[c] ?? ""))
          .join(",")
      )
      .join("\n");
    const blob = new Blob([`${header}\n${body}`], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${response.trace_id || "results"}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      {/* Sidebar */}
      <aside className="w-full shrink-0 border-b border-border bg-surface p-5 lg:w-72 lg:border-b-0 lg:border-r">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-sky-500/40 bg-sky-500/10 text-sky-400">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-sm font-bold tracking-tight text-slate-100">AgenticSQL Studio</h1>
            <p className="font-mono text-[10px] text-slate-400">v2.0 · LangGraph + PydanticAI</p>
          </div>
        </div>

        {/* Active data source */}
        <div className="mt-5 rounded-xl border border-border bg-panel/60 p-3">
          <div className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <span className="inline-flex items-center gap-1.5">
              <Database className="h-3.5 w-3.5 text-sky-400" />
              Data Source
            </span>
            <span
              className={`h-2 w-2 rounded-full ${
                health?.database === "healthy" ? "bg-emerald-400" : "bg-amber-400"
              }`}
            />
          </div>
          <div className="mt-2 truncate font-mono text-xs text-slate-200">{activeDataset}</div>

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
          <div className="mt-2.5 flex gap-2">
            <button
              onClick={() => fileRef.current?.click()}
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md border border-border bg-canvas px-2.5 py-1.5 text-[11px] text-slate-200 hover:border-sky-500/50 hover:text-sky-300"
            >
              <Upload className="h-3 w-3" />
              Upload CSV
            </button>
            <button
              onClick={handleReset}
              title="Reset session to PostgreSQL"
              className="inline-flex items-center justify-center rounded-md border border-border bg-canvas px-2 py-1.5 text-slate-400 hover:border-rose-500/40 hover:text-rose-300"
            >
              <Trash2 className="h-3 w-3" />
            </button>
          </div>
          {uploadStatus && <p className="mt-1.5 text-[10px] text-slate-400">{uploadStatus}</p>}
        </div>

        {/* Infra summary */}
        <div className="mt-4 space-y-1.5 text-[11px]">
          <div className="flex items-center justify-between rounded-md bg-panel/40 px-2.5 py-1.5">
            <span className="inline-flex items-center gap-1.5 text-slate-400">
              <Layers className="h-3 w-3 text-sky-400" />
              Qdrant Index
            </span>
            <span className="font-mono text-slate-200">{health?.vector_store?.mode || "offline"}</span>
          </div>
          <div className="flex items-center justify-between rounded-md bg-panel/40 px-2.5 py-1.5">
            <span className="inline-flex items-center gap-1.5 text-slate-400">
              <ShieldCheck className="h-3 w-3 text-emerald-400" />
              SQL Guardrail
            </span>
            <span className="font-mono text-slate-200">
              {health?.sql_guardrail_engine || "sqlglot_ast"}
            </span>
          </div>
        </div>

        {/* Governed KPI layer */}
        <div className="mt-5">
          <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            <BookOpen className="h-3.5 w-3.5 text-sky-400" />
            Governed KPI Store ({metrics.length})
          </div>
          <div className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
            {metrics.length === 0 ? (
              <p className="text-[11px] text-slate-500">Connect backend to browse semantic KPIs.</p>
            ) : (
              metrics.map((m) => (
                <button
                  key={m.id}
                  onClick={() => runPrompt(`Show ${m.name.toLowerCase()} by month or category`)}
                  className="w-full rounded-lg border border-border/70 bg-panel/40 px-2.5 py-2 text-left transition hover:border-sky-500/40"
                >
                  <div className="text-[11px] font-semibold text-slate-200">{m.name}</div>
                  <div className="truncate font-mono text-[10px] text-slate-500">{m.sql_expression}</div>
                </button>
              ))
            )}
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 p-5 lg:p-7">
        {/* Top bar / tabs */}
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-lg border border-border bg-surface p-1">
            <TabButton active={tab === "analyst"} onClick={() => setTab("analyst")} icon={Sparkles} label="Analyst" />
            <TabButton
              active={tab === "audit"}
              onClick={() => {
                setTab("audit");
                refreshAudit();
              }}
              icon={Activity}
              label={`Audit Traces${auditStats ? ` (${auditStats.total_runs})` : ""}`}
            />
            <TabButton
              active={tab === "architecture"}
              onClick={() => setTab("architecture")}
              icon={GitBranch}
              label="Architecture"
            />
          </div>

          <span className="font-mono text-[11px] text-slate-500">session: {sessionId}</span>
        </div>

        {tab === "analyst" && (
          <div className="space-y-4">
            {/* Prompt input */}
            <div className="rounded-xl border border-border bg-surface p-4">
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
                  placeholder="Ask anything about your data (e.g. gross profit by category in 2025)..."
                  className="flex-1 rounded-lg border border-border bg-canvas px-4 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 focus:border-sky-500/60 focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={isStreaming || !question.trim()}
                  className="inline-flex items-center justify-center gap-2 rounded-lg bg-sky-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {isStreaming ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                  {isStreaming ? "Streaming..." : "Run Agent"}
                </button>
              </form>

              <div className="mt-3 flex flex-wrap gap-1.5">
                {EXAMPLE_PROMPTS.map((ex) => (
                  <button
                    key={ex.label}
                    onClick={() => runPrompt(ex.text)}
                    className={`rounded-full border px-2.5 py-1 text-[11px] transition ${
                      ex.label === "Safety Test"
                        ? "border-rose-500/40 bg-rose-500/10 text-rose-300 hover:bg-rose-500/20"
                        : "border-border bg-panel/60 text-slate-300 hover:border-sky-500/40 hover:text-sky-300"
                    }`}
                  >
                    {ex.label}
                  </button>
                ))}
              </div>
            </div>

            {errorMsg && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
                {errorMsg}
              </div>
            )}

            {/* Live 9-node execution strip */}
            <PipelineStrip traces={liveTraces} isStreaming={isStreaming} activeNodeId={activeNodeId} />

            {/* Final Answer & Insights */}
            {response && (
              <div className="space-y-4">
                <div
                  className={`rounded-xl border p-4 ${
                    response.guardrail_blocked
                      ? "border-rose-500/40 bg-rose-500/5"
                      : "border-border bg-surface"
                  }`}
                >
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-[11px] text-sky-400">{response.trace_id}</span>
                      <span className="rounded bg-panel px-2 py-0.5 font-mono text-[10px] text-slate-300">
                        route: {response.routing_path}
                      </span>
                      <span className="rounded bg-panel px-2 py-0.5 font-mono text-[10px] text-slate-300">
                        planner: {response.planner_engine}
                      </span>
                      <span className="rounded bg-panel px-2 py-0.5 font-mono text-[10px] text-slate-300">
                        retrieval: {response.retrieval_mode}
                      </span>
                      {response.matched_metrics.map((m) => (
                        <span
                          key={m.id}
                          className="rounded-full border border-sky-500/40 bg-sky-500/10 px-2 py-0.5 text-[10px] font-medium text-sky-300"
                        >
                          KPI: {m.name}
                        </span>
                      ))}
                    </div>
                    <span className="font-mono text-[11px] text-slate-400">
                      {(response.total_time * 1000).toFixed(0)} ms total · {response.retry_count} retries
                    </span>
                  </div>
                  <div className="whitespace-pre-line text-sm leading-relaxed text-slate-100">
                    {response.answer}
                  </div>
                </div>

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
                  <div className="rounded-xl border border-border bg-surface">
                    <div className="flex items-center justify-between border-b border-border px-4 py-2.5">
                      <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Query Results ({response.total_rows} rows)
                      </span>
                      <button
                        onClick={exportCsv}
                        className="inline-flex items-center gap-1.5 rounded-md border border-border bg-panel px-2.5 py-1 text-[11px] text-slate-300 hover:border-sky-500/50 hover:text-sky-300"
                      >
                        <Download className="h-3 w-3" />
                        Export CSV
                      </button>
                    </div>
                    <div className="max-h-80 overflow-auto">
                      <table className="w-full text-left text-xs">
                        <thead className="sticky top-0 bg-panel text-[11px] uppercase text-slate-400">
                          <tr>
                            {response.columns.map((col) => (
                              <th key={col} className="whitespace-nowrap px-4 py-2 font-mono">
                                {col}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border/50 font-mono text-[11px]">
                          {response.query_result.slice(0, 50).map((row, idx) => (
                            <tr key={idx} className="hover:bg-panel/40">
                              {response.columns.map((col) => (
                                <td key={col} className="whitespace-nowrap px-4 py-1.5 text-slate-300">
                                  {String(row[col] ?? "")}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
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
  );
}

function TabButton({
  active,
  onClick,
  icon: Icon,
  label,
}: {
  active: boolean;
  onClick: () => void;
  icon: typeof Sparkles;
  label: string;
}) {
  return (
    <button
      onClick={onClick}
      className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
        active ? "bg-panel text-sky-300" : "text-slate-400 hover:text-slate-200"
      }`}
    >
      <Icon className="h-3.5 w-3.5" />
      {label}
    </button>
  );
}
