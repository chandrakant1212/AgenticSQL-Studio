"""
Pydantic request/response schemas for the AgenticSQL Studio API.
"""

from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------

class QueryRequest(BaseModel):
    """Request body for the /api/query and /api/query/stream endpoints."""

    question: str = Field(..., min_length=1, max_length=2000, description="Natural language question")
    session_id: str = Field(default="default", description="Session ID for conversation context")


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

class MatchedMetric(BaseModel):
    id: str
    name: str
    description: str = ""
    sql_expression: str = ""
    default_filter: str = ""
    score: float = 0.0


class SQLAttempt(BaseModel):
    attempt: int
    sql: str = ""
    validator_passed: bool = False
    validator_engine: str = ""
    validation_error: str = ""
    blocked_rule: str = ""
    referenced_tables: list[str] = Field(default_factory=list)
    execution_error: str = ""
    error_analysis: str = ""
    row_count: int | None = None
    execution_time_ms: float | None = None


class NodeTrace(BaseModel):
    node: str
    status: str
    duration_ms: float = 0.0
    detail: str = ""


class QueryResponse(BaseModel):
    """Response from the /api/query endpoint."""

    trace_id: str = Field(default="", description="Unique audit trace identifier")
    answer: str = Field(..., description="Natural language answer")
    sql: str = Field(default="", description="Generated SQL query")
    sql_explanation: str = Field(default="", description="Plain-English SQL explanation")
    chart_json: str = Field(default="", description="Plotly chart as JSON (backward compat)")
    chart_config: dict[str, Any] = Field(default_factory=dict, description="Structured chart spec for Next.js/Recharts")
    insights: str = Field(default="", description="Business insights as JSON")
    execution_time: float = Field(default=0.0, description="SQL execution time in seconds")
    total_time: float = Field(default=0.0, description="Total processing time in seconds")
    retry_count: int = Field(default=0, description="Number of SQL correction attempts")
    status: str = Field(default="success", description="success/corrected/blocked/failed/out_of_scope/error")
    routing_path: str = Field(default="llm_planner")
    planner_engine: str = Field(default="langchain")
    retrieval_mode: str = Field(default="introspection")
    relevant_tables: list[str] = Field(default_factory=list)
    matched_metrics: list[MatchedMetric] = Field(default_factory=list)
    guardrail_result: dict[str, Any] = Field(default_factory=dict)
    guardrail_blocked: bool = Field(default=False)
    sql_attempts: list[SQLAttempt] = Field(default_factory=list)
    node_traces: list[NodeTrace] = Field(default_factory=list)
    query_result: list[dict[str, Any]] = Field(default_factory=list, description="Raw query results (first N rows)")
    columns: list[str] = Field(default_factory=list, description="Column names")
    total_rows: int = Field(default=0, description="Total result row count")


class QueryHistoryItem(BaseModel):
    """A single item in query history."""

    trace_id: str = ""
    question: str
    sql: str = ""
    status: str = ""
    execution_time: float = 0.0
    retry_count: int = 0
    timestamp: str = ""
    answer: str = ""


class QueryHistoryResponse(BaseModel):
    """Response for query history endpoint."""

    history: list[QueryHistoryItem] = Field(default_factory=list)
    session_id: str = ""


class SchemaTableInfo(BaseModel):
    """Schema information for a single table."""

    table_name: str
    columns: list[dict[str, Any]]
    primary_keys: list[str]
    foreign_keys: list[dict[str, str]]


class SchemaResponse(BaseModel):
    """Response from the /api/schema endpoint."""

    tables: list[SchemaTableInfo] = Field(default_factory=list)
    relationships: list[dict[str, str]] = Field(default_factory=list)


class HealthResponse(BaseModel):
    """Response from the /api/health endpoint."""

    status: str
    database: str
    vector_store: dict[str, Any] = Field(default_factory=dict)
    audit_store: str = ""
    sql_guardrail_engine: str = ""
    pydantic_ai_available: bool = False
    message: str = ""
    version: str = "2.0.0"
