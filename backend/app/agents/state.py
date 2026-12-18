"""
LangGraph agent state definition.

Defines the shared state that flows through all nodes in the agent graph,
including observability, semantic KPI retrieval, SQL attempt history, and
AST guardrail audit metadata.
"""

from typing import Any, TypedDict


def merge_dicts(left: dict, right: dict) -> dict:
    """Merge two dicts, with right taking precedence."""
    merged = left.copy()
    merged.update(right)
    return merged


class AgentState(TypedDict, total=False):
    """State dictionary for the LangGraph agent workflow."""

    # Core conversation & identity
    trace_id: str
    session_id: str
    user_question: str
    conversation_history: list

    # Routing & Semantic Retrieval (Fast Router + Qdrant + PydanticAI)
    is_data_question: bool
    routing_path: str
    planner_engine: str
    retrieval_mode: str
    relevant_tables: list
    relevant_schema: str
    matched_metrics: list
    reference_examples: list
    semantic_context: str

    # SQL Generation, AST Validation & Self-Correction Loop
    generated_sql: str
    validated_sql: str
    sql_valid: bool
    validation_error: str
    guardrail_result: dict
    guardrail_blocked: bool
    sql_error: str
    error_analysis: str
    sql_attempts: list
    retry_count: int
    max_retries: int

    # Execution & Presentation
    query_result: list
    dataframe: dict
    columns: list
    total_rows: int
    execution_time: float
    chart_config: dict
    chart_json: str
    insights: str
    sql_explanation: str
    final_answer: str
    status: str
    total_time: float

    # Live Observability
    node_traces: list


# Default state values for initialization
DEFAULT_STATE = {
    "trace_id": "",
    "session_id": "default",
    "user_question": "",
    "conversation_history": [],
    "is_data_question": True,
    "routing_path": "llm_planner",
    "planner_engine": "langchain",
    "retrieval_mode": "introspection",
    "relevant_tables": [],
    "relevant_schema": "",
    "matched_metrics": [],
    "reference_examples": [],
    "semantic_context": "",
    "generated_sql": "",
    "validated_sql": "",
    "sql_valid": False,
    "validation_error": "",
    "guardrail_result": {},
    "guardrail_blocked": False,
    "sql_error": "",
    "error_analysis": "",
    "sql_attempts": [],
    "retry_count": 0,
    "max_retries": 3,
    "query_result": [],
    "dataframe": {},
    "columns": [],
    "total_rows": 0,
    "execution_time": 0.0,
    "chart_config": {},
    "chart_json": "",
    "insights": "",
    "sql_explanation": "",
    "final_answer": "",
    "status": "pending",
    "node_traces": [],
}
