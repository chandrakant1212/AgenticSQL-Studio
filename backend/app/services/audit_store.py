"""
Persistent Agent Audit Trail Store.

Logs every query execution with full decision traceability:
- trace_id, session_id, question, status
- routing_path (fast_path_blocked / fast_path_oos / llm_planner)
- retrieved tables & governed KPI definitions
- every SQL attempt (for side-by-side self-correction diffs)
- node-by-node execution timeline with latencies (ms)
- AST guardrail verdict

Uses PostgreSQL when reachable, otherwise gracefully falls back to a local
SQLite file (or custom AUDIT_DB_URL) so audit persistence works in every environment.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, create_engine, desc, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)


class AuditBase(DeclarativeBase):
    """Separate declarative base for audit logs so it can fall back to SQLite independently."""


class AgentAuditLog(AuditBase):
    """Immutable audit record of one agentic workflow run."""

    __tablename__ = "agent_audit_logs"

    trace_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(128), index=True, default="default")
    question: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, default="pending")
    routing_path: Mapped[str] = mapped_column(String(64), default="llm_planner")
    retrieval_mode: Mapped[str] = mapped_column(String(64), default="introspection")
    relevant_tables_json: Mapped[str] = mapped_column(Text, default="[]")
    matched_metrics_json: Mapped[str] = mapped_column(Text, default="[]")
    final_sql: Mapped[str] = mapped_column(Text, default="")
    sql_attempts_json: Mapped[str] = mapped_column(Text, default="[]")
    node_traces_json: Mapped[str] = mapped_column(Text, default="[]")
    guardrail_json: Mapped[str] = mapped_column(Text, default="{}")
    guardrail_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    total_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    answer_preview: Mapped[str] = mapped_column(Text, default="")
    error_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )

    def to_dict(self, include_details: bool = True) -> dict[str, Any]:
        """Serialize audit record for API responses."""
        data: dict[str, Any] = {
            "trace_id": self.trace_id,
            "session_id": self.session_id,
            "question": self.question,
            "status": self.status,
            "routing_path": self.routing_path,
            "retrieval_mode": self.retrieval_mode,
            "relevant_tables": json.loads(self.relevant_tables_json or "[]"),
            "matched_metrics": json.loads(self.matched_metrics_json or "[]"),
            "final_sql": self.final_sql,
            "guardrail_blocked": bool(self.guardrail_blocked),
            "retry_count": self.retry_count,
            "total_rows": self.total_rows,
            "total_latency_ms": round(float(self.total_latency_ms or 0.0), 2),
            "answer_preview": self.answer_preview,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat() if self.created_at else "",
        }
        if include_details:
            data["sql_attempts"] = json.loads(self.sql_attempts_json or "[]")
            data["node_traces"] = json.loads(self.node_traces_json or "[]")
            data["guardrail"] = json.loads(self.guardrail_json or "{}")
        return data


class AuditStore:
    """Thread-safe persistence wrapper for AgentAuditLog."""

    def __init__(self, db_url: str | None = None):
        self._explicit_url = db_url
        self._engine: Engine | None = None
        self._session_factory: sessionmaker | None = None
        self._backend: str = "uninitialized"

    @property
    def backend(self) -> str:
        self._ensure_initialized()
        return self._backend

    def _default_sqlite_url(self) -> str:
        data_dir = Path(__file__).resolve().parents[2] / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(data_dir / 'audit_logs.db').as_posix()}"

    def _try_connect(self, url: str) -> Engine:
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {"connect_timeout": 3}
        engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True, echo=False)
        AuditBase.metadata.create_all(engine)
        return engine

    def _ensure_initialized(self) -> None:
        if self._engine is not None and self._session_factory is not None:
            return

        settings = get_settings()
        candidates: list[tuple[str, str]] = []
        if self._explicit_url:
            label = "sqlite" if self._explicit_url.startswith("sqlite") else "postgres"
            candidates.append((label, self._explicit_url))
        else:
            if settings.AUDIT_DB_URL:
                label = "sqlite" if settings.AUDIT_DB_URL.startswith("sqlite") else "postgres"
                candidates.append((label, settings.AUDIT_DB_URL))
            else:
                candidates.append(("postgres", settings.DATABASE_URL))
            candidates.append(("sqlite_fallback", self._default_sqlite_url()))

        for label, url in candidates:
            try:
                engine = self._try_connect(url)
                self._engine = engine
                self._session_factory = sessionmaker(bind=engine, expire_on_commit=False)
                self._backend = label
                logger.info("AuditStore initialized using backend=%s", label)
                return
            except Exception as e:
                logger.warning("AuditStore could not initialize %s (%s); trying fallback", label, e)

        raise RuntimeError("Could not initialize AuditStore on any database backend")

    def record_trace(self, trace_data: dict[str, Any]) -> None:
        """Persist a completed agent trace."""
        try:
            self._ensure_initialized()
            assert self._session_factory is not None
            with self._session_factory() as session:
                log = AgentAuditLog(
                    trace_id=str(trace_data["trace_id"]),
                    session_id=str(trace_data.get("session_id", "default")),
                    question=str(trace_data.get("question", "")),
                    status=str(trace_data.get("status", "unknown")),
                    routing_path=str(trace_data.get("routing_path", "llm_planner")),
                    retrieval_mode=str(trace_data.get("retrieval_mode", "introspection")),
                    relevant_tables_json=json.dumps(trace_data.get("relevant_tables", [])),
                    matched_metrics_json=json.dumps(trace_data.get("matched_metrics", [])),
                    final_sql=str(trace_data.get("final_sql", "")),
                    sql_attempts_json=json.dumps(trace_data.get("sql_attempts", [])),
                    node_traces_json=json.dumps(trace_data.get("node_traces", [])),
                    guardrail_json=json.dumps(trace_data.get("guardrail", {})),
                    guardrail_blocked=bool(trace_data.get("guardrail_blocked", False)),
                    retry_count=int(trace_data.get("retry_count", 0)),
                    total_rows=int(trace_data.get("total_rows", 0)),
                    total_latency_ms=float(trace_data.get("total_latency_ms", 0.0)),
                    answer_preview=str(trace_data.get("answer_preview", ""))[:300],
                    error_message=str(trace_data.get("error_message", ""))[:500],
                )
                session.merge(log)
                session.commit()
        except Exception as e:
            logger.warning("Failed to persist audit trace: %s", e)

    def list_traces(
        self,
        limit: int = 50,
        session_id: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        """List recent audit traces ordered newest first."""
        self._ensure_initialized()
        assert self._session_factory is not None
        with self._session_factory() as session:
            stmt = select(AgentAuditLog).order_by(desc(AgentAuditLog.created_at)).limit(max(1, min(limit, 200)))
            if session_id:
                stmt = stmt.where(AgentAuditLog.session_id == session_id)
            if status:
                stmt = stmt.where(AgentAuditLog.status == status)
            rows = session.execute(stmt).scalars().all()
            return [row.to_dict(include_details=True) for row in rows]

    def get_trace(self, trace_id: str) -> dict[str, Any] | None:
        """Fetch a single audit trace by trace_id."""
        self._ensure_initialized()
        assert self._session_factory is not None
        with self._session_factory() as session:
            row = session.get(AgentAuditLog, trace_id)
            return row.to_dict(include_details=True) if row else None

    def get_summary_stats(self) -> dict[str, Any]:
        """Compute lightweight governance summary metrics from persisted traces."""
        traces = self.list_traces(limit=200)
        total = len(traces)
        if total == 0:
            return {
                "total_runs": 0,
                "success_rate": 0.0,
                "self_corrected_runs": 0,
                "guardrail_blocks": 0,
                "fast_path_runs": 0,
                "avg_latency_ms": 0.0,
                "backend": self.backend,
            }
        success = sum(1 for t in traces if t["status"] in ("success", "corrected"))
        corrected = sum(1 for t in traces if t["status"] == "corrected")
        blocked = sum(1 for t in traces if t["guardrail_blocked"])
        fast_path = sum(1 for t in traces if t["routing_path"].startswith("fast_path"))
        avg_lat = sum(t["total_latency_ms"] for t in traces) / total
        return {
            "total_runs": total,
            "success_rate": round(100.0 * success / total, 1),
            "self_corrected_runs": corrected,
            "guardrail_blocks": blocked,
            "fast_path_runs": fast_path,
            "avg_latency_ms": round(avg_lat, 1),
            "backend": self.backend,
        }


_audit_store: AuditStore | None = None


def get_audit_store() -> AuditStore:
    """Return singleton AuditStore instance."""
    global _audit_store
    if _audit_store is None:
        _audit_store = AuditStore()
    return _audit_store
