"""
FastAPI application entry point for AgenticSQL Studio v2.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import audit, health, metrics, query, schema, session
from app.config import get_settings
from app.database.connection import dispose_engines
from app.database.seed import create_readonly_user, create_tables, seed_database
from app.services.audit_store import get_audit_store
from app.services.vector_store import get_vector_store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle manager."""
    logger.info("Starting AgenticSQL Studio v2 backend...")
    settings = get_settings()
    logger.info("LLM Provider: %s, Model: %s", settings.LLM_PROVIDER, settings.LLM_MODEL)

    # Initialize database
    try:
        create_tables()
        seed_database()
        create_readonly_user()
        logger.info("Database initialization complete")
    except Exception as e:
        logger.error("Database initialization failed: %s", e)
        logger.warning("Application will start in degraded DB mode")

    # Warm up Qdrant vector store & AuditStore
    try:
        vs = get_vector_store()
        logger.info("Vector store ready: %s", vs.get_status())
    except Exception as e:
        logger.warning("Vector store warmup warning: %s", e)

    try:
        audit_store = get_audit_store()
        logger.info("Audit store ready: backend=%s", audit_store.backend)
    except Exception as e:
        logger.warning("Audit store warmup warning: %s", e)

    yield

    logger.info("Shutting down AgenticSQL Studio backend...")
    dispose_engines()


settings = get_settings()
cors_origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]

app = FastAPI(
    title="AgenticSQL Studio — Autonomous Data Analyst",
    description=(
        "Full-stack stateful agentic Text-to-SQL platform with LangGraph, PydanticAI, "
        "Qdrant semantic KPI retrieval, sqlglot AST guardrails, SSE trace streaming, "
        "and persistent audit logging."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(query.router)
app.include_router(schema.router)
app.include_router(health.router)
app.include_router(session.router)
app.include_router(audit.router)
app.include_router(metrics.router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "AgenticSQL Studio — Autonomous Data Analyst",
        "version": "2.0.0",
        "docs": "/docs",
        "health": "/api/health",
        "stream": "/api/query/stream",
        "metrics": "/api/metrics",
        "audit": "/api/audit",
    }
