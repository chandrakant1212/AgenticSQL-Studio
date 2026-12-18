export type QueryStatus =
  | "pending"
  | "success"
  | "corrected"
  | "blocked"
  | "failed"
  | "out_of_scope"
  | "error";

export interface MatchedMetric {
  id: string;
  name: string;
  description: string;
  sql_expression: string;
  default_filter: string;
  score: number;
}

export interface SQLAttempt {
  attempt: number;
  sql: string;
  validator_passed: boolean;
  validator_engine: string;
  validation_error: string;
  blocked_rule: string;
  referenced_tables: string[];
  execution_error: string;
  error_analysis: string;
  row_count: number | null;
  execution_time_ms: number | null;
}

export interface NodeTrace {
  node: string;
  status: "ok" | "retried" | "blocked" | "skipped" | "running" | "pending";
  duration_ms: number;
  detail: string;
}

export interface ChartConfig {
  chart_type?: string;
  x_axis?: string;
  y_axis?: string;
  title?: string;
  color_column?: string;
}

export interface GuardrailResult {
  is_valid?: boolean;
  reason?: string;
  engine?: string;
  statement_type?: string;
  referenced_tables?: string[];
  blocked_rule?: string;
  checks_passed?: string[];
}

export interface QueryResponse {
  trace_id: string;
  answer: string;
  sql: string;
  sql_explanation: string;
  chart_json: string;
  chart_config: ChartConfig;
  insights: string;
  execution_time: number;
  total_time: number;
  retry_count: number;
  status: QueryStatus;
  routing_path: string;
  planner_engine: string;
  retrieval_mode: string;
  relevant_tables: string[];
  matched_metrics: MatchedMetric[];
  guardrail_result: GuardrailResult;
  guardrail_blocked: boolean;
  sql_attempts: SQLAttempt[];
  node_traces: NodeTrace[];
  query_result: Record<string, unknown>[];
  columns: string[];
  total_rows: number;
}

export interface AuditTrace {
  trace_id: string;
  session_id: string;
  question: string;
  status: QueryStatus;
  routing_path: string;
  retrieval_mode: string;
  relevant_tables: string[];
  matched_metrics: MatchedMetric[];
  final_sql: string;
  sql_attempts: SQLAttempt[];
  node_traces: NodeTrace[];
  guardrail: GuardrailResult;
  guardrail_blocked: boolean;
  retry_count: number;
  total_rows: number;
  total_latency_ms: number;
  answer_preview: string;
  error_message: string;
  created_at: string;
}

export interface AuditStats {
  total_runs: number;
  success_rate: number;
  self_corrected_runs: number;
  guardrail_blocks: number;
  fast_path_runs: number;
  avg_latency_ms: number;
  backend: string;
}

export interface SemanticMetric {
  id: string;
  name: string;
  description: string;
  tables: string[];
  sql_expression: string;
  default_filter: string;
  synonyms: string[];
}

export interface VectorStoreStatus {
  mode: string;
  collection: string;
  points_count: number;
  metrics_count: number;
  examples_count: number;
  qdrant_url: string;
}

export interface HealthStatus {
  status: string;
  database: string;
  vector_store: VectorStoreStatus;
  audit_store: string;
  sql_guardrail_engine: string;
  pydantic_ai_available: boolean;
  message: string;
  version: string;
}

export interface GraphTopology {
  nodes: { id: string; label: string; role: string; kind: string }[];
  edges: { source: string; target: string; label: string }[];
}

export interface StreamNodeEvent extends NodeTrace {
  trace_id: string;
  retry_count: number;
  attempt_count: number;
}
