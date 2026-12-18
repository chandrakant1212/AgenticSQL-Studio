import type {
  AuditStats,
  AuditTrace,
  GraphTopology,
  HealthStatus,
  QueryResponse,
  SemanticMetric,
  StreamNodeEvent,
  VectorStoreStatus,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export async function fetchHealth(): Promise<HealthStatus> {
  const res = await fetch(`${API_BASE}/api/health`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Health check failed (${res.status})`);
  return res.json();
}

export async function fetchMetrics(): Promise<{
  version: string;
  domain: string;
  metrics: SemanticMetric[];
  examples_count: number;
  vector_store: VectorStoreStatus;
}> {
  const res = await fetch(`${API_BASE}/api/metrics`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Metrics fetch failed (${res.status})`);
  return res.json();
}

export async function fetchAudit(): Promise<{
  stats: AuditStats;
  traces: AuditTrace[];
}> {
  const res = await fetch(`${API_BASE}/api/audit?limit=40`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Audit fetch failed (${res.status})`);
  return res.json();
}

export async function fetchGraphMetadata(): Promise<GraphTopology> {
  const res = await fetch(`${API_BASE}/api/graph/metadata`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Graph metadata fetch failed (${res.status})`);
  return res.json();
}

export async function uploadCsvDataset(
  sessionId: string,
  file: File
): Promise<{ message: string; table_name: string; rows: number; columns: string[] }> {
  const form = new FormData();
  form.append("session_id", sessionId);
  form.append("file", file);
  const res = await fetch(`${API_BASE}/api/session/upload`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Upload failed");
  }
  return res.json();
}

export async function clearSession(sessionId: string): Promise<void> {
  await fetch(`${API_BASE}/api/session?session_id=${encodeURIComponent(sessionId)}`, {
    method: "DELETE",
  });
}

export interface StreamHandlers {
  onStart?: (data: { trace_id: string; session_id: string; question: string }) => void;
  onNode?: (event: StreamNodeEvent) => void;
  onComplete?: (response: QueryResponse) => void;
  onError?: (message: string) => void;
}

export async function streamQuery(
  question: string,
  sessionId: string,
  handlers: StreamHandlers,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/query/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, session_id: sessionId }),
    signal,
  });

  if (!res.ok || !res.body) {
    throw new Error(`Stream request failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const processBlock = (block: string) => {
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    const raw = dataLines.join("\n");
    try {
      const parsed = JSON.parse(raw);
      if (eventName === "trace_start") handlers.onStart?.(parsed);
      else if (eventName === "node_update") handlers.onNode?.(parsed);
      else if (eventName === "complete") handlers.onComplete?.(parsed);
      else if (eventName === "error") handlers.onError?.(parsed.message || "Agent execution error");
    } catch {
      handlers.onError?.(`Failed to parse stream event: ${eventName}`);
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() || "";
    for (const part of parts) {
      if (part.trim()) processBlock(part);
    }
  }
  if (buffer.trim()) processBlock(buffer);
}
