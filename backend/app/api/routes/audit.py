"""
Audit & Observability API endpoints.

GET /api/audit           — List recent immutable agent execution traces + summary stats.
GET /api/audit/{trace_id} — Fetch complete trace details including SQL attempts & node timeline.
GET /api/graph/metadata  — Return LangGraph topology for live visualization.
"""

from fastapi import APIRouter, HTTPException, Query

from app.agents.graph import GRAPH_TOPOLOGY
from app.services.audit_store import get_audit_store

router = APIRouter(prefix="/api", tags=["observability"])


@router.get("/audit")
async def list_audit_traces(
    limit: int = Query(default=30, ge=1, le=200),
    session_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> dict:
    """Return persisted audit traces and summary governance statistics."""
    store = get_audit_store()
    traces = store.list_traces(limit=limit, session_id=session_id, status=status)
    stats = store.get_summary_stats()
    return {"stats": stats, "traces": traces}


@router.get("/audit/{trace_id}")
async def get_audit_trace(trace_id: str) -> dict:
    """Return a single audit trace by ID."""
    trace = get_audit_store().get_trace(trace_id)
    if trace is None:
        raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found")
    return trace


@router.get("/graph/metadata")
async def get_graph_metadata() -> dict:
    """Return the declarative 9-node LangGraph topology."""
    return GRAPH_TOPOLOGY
