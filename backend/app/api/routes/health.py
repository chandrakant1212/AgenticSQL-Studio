"""
Health check API endpoint.

GET /api/health — Application, database, Qdrant, AuditStore, and guardrail status.
"""

from fastapi import APIRouter

from app.api.schemas import HealthResponse
from app.database.connection import check_database_health
from app.services.audit_store import get_audit_store
from app.services.pydantic_agents import HAS_PYDANTIC_AI
from app.services.sql_safety import HAS_SQLGLOT
from app.services.vector_store import get_vector_store

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Check application, database, vector store, and safety engine health."""
    db_health = check_database_health()
    vector_status = get_vector_store().get_status()
    audit_backend = get_audit_store().backend

    return HealthResponse(
        status="healthy" if db_health["status"] == "healthy" else "degraded",
        database=db_health["status"],
        vector_store=vector_status,
        audit_store=audit_backend,
        sql_guardrail_engine="sqlglot_ast" if HAS_SQLGLOT else "sqlparse_fallback",
        pydantic_ai_available=HAS_PYDANTIC_AI,
        message=db_health.get("message", ""),
        version="2.0.0",
    )
