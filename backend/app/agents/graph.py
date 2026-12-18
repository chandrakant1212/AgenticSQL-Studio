"""
LangGraph agent workflow definition with live node-level observability,
SSE streaming, persistent audit logging, and checkpointing.

Workflow:
    START → query_planner (fast_router → Qdrant → PydanticAI) → [is_data_question?]
        No  → response_builder → END
        Yes → sql_generator (schema + KPIs + few-shot SQL) → sql_validator (sqlglot AST) → [sql_valid?]
            No  → response_builder → END
            Yes → sql_executor → [has_error?]
                No  → data_analyzer → visualizer → response_builder → END
                Yes → [retry_count < max_retries?]
                    Yes → error_analyzer (PydanticAI) → sql_corrector → sql_validator (loop)
                    No  → response_builder → END
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any, AsyncGenerator, Literal

from langgraph.graph import END, START, StateGraph

from app.agents.nodes.data_analyzer import data_analyzer_node
from app.agents.nodes.error_analyzer import error_analyzer_node
from app.agents.nodes.query_planner import query_planner_node
from app.agents.nodes.response_builder import response_builder_node
from app.agents.nodes.sql_corrector import sql_corrector_node
from app.agents.nodes.sql_executor import sql_executor_node
from app.agents.nodes.sql_generator import sql_generator_node
from app.agents.nodes.sql_validator import sql_validator_node
from app.agents.nodes.visualizer import visualizer_node
from app.agents.state import DEFAULT_STATE, AgentState
from app.config import get_settings
from app.services.audit_store import get_audit_store
from app.services.conversation import get_conversation_manager

try:
    from langgraph.checkpoint.memory import MemorySaver

    HAS_MEMORY_SAVER = True
except ImportError:  # pragma: no cover
    MemorySaver = None  # type: ignore[assignment]
    HAS_MEMORY_SAVER = False

logger = logging.getLogger(__name__)

# Declarative topology metadata exported to GET /api/graph/metadata & UI
GRAPH_TOPOLOGY = {
    "nodes": [
        {"id": "query_planner", "label": "Planner", "role": "Fast Router → Qdrant → PydanticAI", "kind": "reasoning"},
        {"id": "sql_generator", "label": "SQL Gen", "role": "Schema + KPIs + Few-Shot SQL", "kind": "generation"},
        {"id": "sql_validator", "label": "AST Guard", "role": "sqlglot Read-Only AST Check", "kind": "guardrail"},
        {"id": "sql_executor", "label": "Executor", "role": "Read-Only PG / SQLite Runner", "kind": "execution"},
        {"id": "error_analyzer", "label": "Diagnoser", "role": "PydanticAI Error Taxonomy", "kind": "recovery"},
        {"id": "sql_corrector", "label": "Corrector", "role": "Targeted SQL Rewrite", "kind": "recovery"},
        {"id": "data_analyzer", "label": "Insights", "role": "Executive Metric Synthesis", "kind": "analysis"},
        {"id": "visualizer", "label": "Chart Spec", "role": "Optimal Chart Selection", "kind": "analysis"},
        {"id": "response_builder", "label": "Assembler", "role": "Answer + Explanation + Chart", "kind": "output"},
    ],
    "edges": [
        {"source": "query_planner", "target": "sql_generator", "label": "data question"},
        {"source": "query_planner", "target": "response_builder", "label": "fast-path / OOS"},
        {"source": "sql_generator", "target": "sql_validator", "label": ""},
        {"source": "sql_validator", "target": "sql_executor", "label": "AST valid"},
        {"source": "sql_validator", "target": "response_builder", "label": "blocked"},
        {"source": "sql_executor", "target": "data_analyzer", "label": "ok"},
        {"source": "sql_executor", "target": "error_analyzer", "label": "retry < 3"},
        {"source": "sql_executor", "target": "response_builder", "label": "max retries"},
        {"source": "error_analyzer", "target": "sql_corrector", "label": ""},
        {"source": "sql_corrector", "target": "sql_validator", "label": "re-validate"},
        {"source": "data_analyzer", "target": "visualizer", "label": ""},
        {"source": "visualizer", "target": "response_builder", "label": ""},
    ],
}


# ---------------------------------------------------------------------------
# Router functions (conditional edges)
# ---------------------------------------------------------------------------

def route_after_planner(state: dict[str, Any]) -> Literal["sql_generator", "response_builder"]:
    """Route based on whether the question is answerable from the database."""
    if state.get("is_data_question", True):
        return "sql_generator"
    return "response_builder"


def route_after_validator(state: dict[str, Any]) -> Literal["sql_executor", "response_builder"]:
    """Route based on SQL validation result."""
    if state.get("sql_valid", False):
        return "sql_executor"
    return "response_builder"


def route_after_executor(
    state: dict[str, Any],
) -> Literal["data_analyzer", "error_analyzer", "response_builder"]:
    """Route based on SQL execution result."""
    sql_error = state.get("sql_error", "")
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 3)

    if not sql_error:
        return "data_analyzer"
    if retry_count < max_retries:
        return "error_analyzer"
    return "response_builder"


# ---------------------------------------------------------------------------
# Graph construction
# ---------------------------------------------------------------------------

def build_agent_graph(with_checkpointer: bool = False):
    """Build and compile the 9-node LangGraph agent workflow."""
    graph = StateGraph(AgentState)

    graph.add_node("query_planner", query_planner_node)
    graph.add_node("sql_generator", sql_generator_node)
    graph.add_node("sql_validator", sql_validator_node)
    graph.add_node("sql_executor", sql_executor_node)
    graph.add_node("error_analyzer", error_analyzer_node)
    graph.add_node("sql_corrector", sql_corrector_node)
    graph.add_node("data_analyzer", data_analyzer_node)
    graph.add_node("visualizer", visualizer_node)
    graph.add_node("response_builder", response_builder_node)

    graph.add_edge(START, "query_planner")
    graph.add_conditional_edges(
        "query_planner",
        route_after_planner,
        {"sql_generator": "sql_generator", "response_builder": "response_builder"},
    )
    graph.add_edge("sql_generator", "sql_validator")
    graph.add_conditional_edges(
        "sql_validator",
        route_after_validator,
        {"sql_executor": "sql_executor", "response_builder": "response_builder"},
    )
    graph.add_conditional_edges(
        "sql_executor",
        route_after_executor,
        {
            "data_analyzer": "data_analyzer",
            "error_analyzer": "error_analyzer",
            "response_builder": "response_builder",
        },
    )
    graph.add_edge("error_analyzer", "sql_corrector")
    graph.add_edge("sql_corrector", "sql_validator")
    graph.add_edge("data_analyzer", "visualizer")
    graph.add_edge("visualizer", "response_builder")
    graph.add_edge("response_builder", END)

    checkpointer = MemorySaver() if (with_checkpointer and HAS_MEMORY_SAVER and MemorySaver) else None
    compiled = graph.compile(checkpointer=checkpointer)
    logger.info("Agent graph built successfully (checkpointer=%s)", type(checkpointer).__name__ if checkpointer else "none")
    return compiled


_compiled_graph = None


def get_agent_graph():
    """Get or create the cached compiled agent graph."""
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_agent_graph(with_checkpointer=True)
    return _compiled_graph


def _summarize_node_update(node_name: str, update: dict[str, Any]) -> tuple[str, str]:
    """Produce a concise UI status badge & detail summary for a completed node."""
    if node_name == "query_planner":
        if update.get("guardrail_blocked"):
            return "blocked", f"Fast-path blocked: {update.get('guardrail_result', {}).get('reason', 'unsafe intent')}"
        if not update.get("is_data_question", True):
            return "skipped", f"Fast-path/OOS ({update.get('routing_path', 'out_of_scope')})"
        tables = update.get("relevant_tables", [])
        metrics = [m.get("name", m.get("id", "")) for m in update.get("matched_metrics", [])]
        detail = f"{update.get('planner_engine', 'planner')} · {update.get('retrieval_mode', 'db')} · tables: {', '.join(tables) or 'none'}"
        if metrics:
            detail += f" · KPIs: {', '.join(metrics)}"
        return "ok", detail
    if node_name == "sql_generator":
        sql = (update.get("generated_sql") or "").replace("\n", " ")
        return "ok", sql[:120]
    if node_name == "sql_validator":
        if update.get("sql_valid"):
            gr = update.get("guardrail_result", {})
            return "ok", f"{gr.get('engine', 'ast')} verified ({len(gr.get('checks_passed', []))} checks)"
        return "blocked", update.get("validation_error", "Validation blocked")
    if node_name == "sql_executor":
        if update.get("sql_error"):
            return "retried", f"Attempt {update.get('retry_count', 1)} error: {update.get('sql_error', '')[:120]}"
        return "ok", f"{update.get('total_rows', 0)} rows in {update.get('execution_time', 0.0) * 1000:.1f} ms"
    if node_name == "error_analyzer":
        return "retried", str(update.get("error_analysis", ""))[:140]
    if node_name == "sql_corrector":
        sql = (update.get("generated_sql") or "").replace("\n", " ")
        return "retried", f"Rewrote SQL: {sql[:110]}"
    if node_name == "data_analyzer":
        return "ok", "Executive insights synthesized"
    if node_name == "visualizer":
        cfg = update.get("chart_config", {})
        return "ok", f"Selected chart: {cfg.get('chart_type', 'table')}"
    if node_name == "response_builder":
        st = update.get("status", "success")
        if st == "blocked":
            return "blocked", "Returned safety block explanation"
        return "ok", f"Status: {st}"
    return "ok", ""


def _persist_run_records(question: str, session_id: str, final_state: dict[str, Any], total_time: float) -> None:
    """Save conversation context and immutable audit trace."""
    conversation_mgr = get_conversation_manager()
    conversation_mgr.add_message(session_id, "user", question)
    conversation_mgr.add_message(
        session_id,
        "assistant",
        final_state.get("final_answer", ""),
        metadata={
            "trace_id": final_state.get("trace_id", ""),
            "sql": final_state.get("generated_sql", ""),
            "status": final_state.get("status", ""),
            "execution_time": final_state.get("execution_time", 0),
            "retry_count": final_state.get("retry_count", 0),
        },
    )
    get_audit_store().record_trace({
        "trace_id": final_state.get("trace_id", str(uuid.uuid4())),
        "session_id": session_id,
        "question": question,
        "status": final_state.get("status", "unknown"),
        "routing_path": final_state.get("routing_path", "llm_planner"),
        "retrieval_mode": final_state.get("retrieval_mode", "introspection"),
        "relevant_tables": final_state.get("relevant_tables", []),
        "matched_metrics": final_state.get("matched_metrics", []),
        "final_sql": final_state.get("generated_sql", ""),
        "sql_attempts": final_state.get("sql_attempts", []),
        "node_traces": final_state.get("node_traces", []),
        "guardrail": final_state.get("guardrail_result", {}),
        "guardrail_blocked": bool(final_state.get("guardrail_blocked", False)),
        "retry_count": int(final_state.get("retry_count", 0)),
        "total_rows": int(final_state.get("total_rows", 0)),
        "total_latency_ms": round(total_time * 1000, 2),
        "answer_preview": final_state.get("final_answer", ""),
        "error_message": final_state.get("sql_error") or final_state.get("validation_error") or "",
    })


def _build_initial_state(question: str, session_id: str, trace_id: str) -> dict[str, Any]:
    settings = get_settings()
    conversation_mgr = get_conversation_manager()
    return {
        **DEFAULT_STATE,
        "trace_id": trace_id,
        "session_id": session_id,
        "user_question": question,
        "conversation_history": conversation_mgr.get_context_messages(session_id),
        "max_retries": settings.MAX_RETRY_COUNT,
        "node_traces": [],
        "sql_attempts": [],
    }


async def stream_agent(
    question: str,
    session_id: str = "default",
) -> AsyncGenerator[dict[str, Any], None]:
    """
    Execute the agent workflow while yielding live node-by-node events for SSE.

    Emitted event types:
    - trace_start: {trace_id, session_id, question}
    - node_update: {node, status, duration_ms, detail, attempt_count}
    - complete: {state}
    - error: {trace_id, message}
    """
    trace_id = f"tr_{uuid.uuid4().hex[:12]}"
    initial_state = _build_initial_state(question, session_id, trace_id)
    merged_state: dict[str, Any] = dict(initial_state)
    node_traces: list[dict[str, Any]] = []

    yield {
        "event": "trace_start",
        "data": {"trace_id": trace_id, "session_id": session_id, "question": question},
    }

    start_total = time.perf_counter()
    last_ts = start_total

    try:
        graph = get_agent_graph()
        config = {"configurable": {"thread_id": f"{session_id}:{trace_id}"}}

        for chunk in graph.stream(initial_state, config=config, stream_mode="updates"):
            now = time.perf_counter()
            for node_name, node_update in chunk.items():
                if not isinstance(node_update, dict):
                    continue
                duration_ms = round((now - last_ts) * 1000, 2)
                last_ts = now
                merged_state.update(node_update)
                node_status, detail = _summarize_node_update(node_name, node_update)
                trace_entry = {
                    "node": node_name,
                    "status": node_status,
                    "duration_ms": duration_ms,
                    "detail": detail,
                }
                node_traces.append(trace_entry)
                merged_state["node_traces"] = list(node_traces)

                yield {
                    "event": "node_update",
                    "data": {
                        **trace_entry,
                        "trace_id": trace_id,
                        "retry_count": merged_state.get("retry_count", 0),
                        "attempt_count": len(merged_state.get("sql_attempts", [])),
                    },
                }

        total_time = time.perf_counter() - start_total
        merged_state["total_time"] = total_time
        merged_state["node_traces"] = node_traces
        _persist_run_records(question, session_id, merged_state, total_time)

        yield {
            "event": "complete",
            "data": merged_state,
        }

    except Exception as e:
        total_time = time.perf_counter() - start_total
        logger.error("Streaming agent execution failed: %s", e, exc_info=True)
        err_state = {
            **merged_state,
            "final_answer": f"An error occurred while processing your question: {str(e)}",
            "status": "error",
            "sql_error": str(e),
            "total_time": total_time,
            "node_traces": node_traces,
        }
        _persist_run_records(question, session_id, err_state, total_time)
        yield {"event": "error", "data": {"trace_id": trace_id, "message": str(e)}}


async def run_agent(
    question: str,
    session_id: str = "default",
) -> dict[str, Any]:
    """Run the full agent workflow synchronously and return the final state."""
    final_state: dict[str, Any] | None = None
    async for event in stream_agent(question=question, session_id=session_id):
        if event["event"] == "complete":
            final_state = event["data"]
        elif event["event"] == "error":
            return {
                **DEFAULT_STATE,
                "trace_id": event["data"].get("trace_id", ""),
                "user_question": question,
                "final_answer": f"An error occurred while processing your question: {event['data'].get('message', '')}",
                "status": "error",
                "sql_error": event["data"].get("message", ""),
                "total_time": 0.0,
            }
    return final_state or {**DEFAULT_STATE, "user_question": question, "status": "error"}
