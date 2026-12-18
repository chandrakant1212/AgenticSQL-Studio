"""
Query API endpoints.

POST /api/query        — Full synchronous agent execution with rich trace payload.
POST /api/query/stream — Server-Sent Events (SSE) live node-by-node execution stream.
GET  /api/query/history
DELETE /api/query/history
"""

import json
import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.agents.graph import run_agent, stream_agent
from app.api.schemas import (
    QueryHistoryItem,
    QueryHistoryResponse,
    QueryRequest,
    QueryResponse,
)
from app.services.conversation import get_conversation_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["query"])

_query_history: dict[str, list[dict[str, Any]]] = {}


def _build_query_response(result: dict[str, Any]) -> QueryResponse:
    """Convert final LangGraph state into QueryResponse."""
    return QueryResponse(
        trace_id=result.get("trace_id", ""),
        answer=result.get("final_answer", ""),
        sql=result.get("generated_sql", ""),
        sql_explanation=result.get("sql_explanation", ""),
        chart_json=result.get("chart_json", ""),
        chart_config=result.get("chart_config", {}) or {},
        insights=result.get("insights", ""),
        execution_time=result.get("execution_time", 0.0),
        total_time=result.get("total_time", 0.0),
        retry_count=result.get("retry_count", 0),
        status=result.get("status", "success"),
        routing_path=result.get("routing_path", "llm_planner"),
        planner_engine=result.get("planner_engine", "langchain"),
        retrieval_mode=result.get("retrieval_mode", "introspection"),
        relevant_tables=result.get("relevant_tables", []) or [],
        matched_metrics=result.get("matched_metrics", []) or [],
        guardrail_result=result.get("guardrail_result", {}) or {},
        guardrail_blocked=bool(result.get("guardrail_blocked", False)),
        sql_attempts=result.get("sql_attempts", []) or [],
        node_traces=result.get("node_traces", []) or [],
        query_result=(result.get("query_result", []) or [])[:100],
        columns=result.get("columns", []) or [],
        total_rows=result.get("total_rows", 0),
    )


def _format_sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, default=str)
    return f"event: {event}\ndata: {payload}\n\n"


@router.post("/query", response_model=QueryResponse)
async def execute_query(request: QueryRequest) -> QueryResponse:
    """Process a natural language question and return full analysis + audit trace."""
    logger.info("Query request: question='%s', session='%s'", request.question[:100], request.session_id)

    try:
        result = await run_agent(question=request.question, session_id=request.session_id)
        response = _build_query_response(result)
        _save_to_history(request.session_id, request.question, response)
        return response
    except Exception as e:
        logger.error("Query execution failed: %s", e, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"An error occurred while processing your question: {str(e)}",
        )


@router.post("/query/stream")
async def execute_query_stream(request: QueryRequest) -> StreamingResponse:
    """
    Stream live LangGraph node updates via Server-Sent Events (SSE).

    Events:
    - trace_start
    - node_update
    - complete (serialized QueryResponse)
    - error
    """

    async def event_generator():
        async for evt in stream_agent(question=request.question, session_id=request.session_id):
            event_type = evt["event"]
            if event_type == "complete":
                response = _build_query_response(evt["data"])
                _save_to_history(request.session_id, request.question, response)
                yield _format_sse("complete", response.model_dump())
            else:
                yield _format_sse(event_type, evt["data"])

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/query/history", response_model=QueryHistoryResponse)
async def get_query_history(session_id: str = "default") -> QueryHistoryResponse:
    """Get query history for a session."""
    history = _query_history.get(session_id, [])
    return QueryHistoryResponse(
        history=[QueryHistoryItem(**h) for h in history],
        session_id=session_id,
    )


@router.delete("/query/history")
async def clear_query_history(session_id: str = "default") -> dict:
    """Clear query history for a session."""
    _query_history.pop(session_id, None)
    get_conversation_manager().clear(session_id)
    return {"message": "History cleared", "session_id": session_id}


def _save_to_history(session_id: str, question: str, response: QueryResponse) -> None:
    """Save a query to in-memory session history (full record is in AuditStore)."""
    _query_history.setdefault(session_id, []).append({
        "trace_id": response.trace_id,
        "question": question,
        "sql": response.sql,
        "status": response.status,
        "execution_time": response.execution_time,
        "retry_count": response.retry_count,
        "timestamp": datetime.now().isoformat(),
        "answer": response.answer[:200],
    })
    if len(_query_history[session_id]) > 50:
        _query_history[session_id] = _query_history[session_id][-50:]
