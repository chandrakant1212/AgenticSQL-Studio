# CLAUDE.md — AgenticSQL Studio

Guidance for AI coding agents (Claude Code, Antigravity, etc.) working inside this repository.

## Architecture Overview

- `backend/` — FastAPI + Python 3.12 agent backend
  - `app/agents/graph.py`: 9-node **LangGraph** state machine with `MemorySaver` checkpointer and `stream_agent()` SSE generator.
  - `app/services/fast_router.py`: Sub-millisecond deterministic pre-LLM router (`blocked_intent` / `out_of_scope` / `llm_planner`).
  - `app/services/vector_store.py`: **Qdrant** hybrid vector store indexing table schemas, governed KPIs (`app/semantic/metrics.yaml`), and verified few-shot SQL examples (falls back to `QdrantClient(":memory:")` when remote Qdrant is unreachable).
  - `app/services/pydantic_agents.py`: **PydanticAI** typed structured output contracts (`QueryPlanOutput`, `ErrorDiagnosisOutput`) with graceful LangChain fallback.
  - `app/services/sql_safety.py`: **`sqlglot` AST** read-only SQL guardrail (recursive tree walk blocking write CTEs, DDL/DML, multi-statement injection, comment smuggling, and dangerous server functions).
  - `app/services/audit_store.py`: Persistent `AgentAuditLog` store (PostgreSQL primary, SQLite fallback) powering `/api/audit`.
- `frontend/` — **Next.js 15 + TypeScript + Tailwind CSS + Recharts** live-trace console (`POST /api/query/stream` SSE consumer).
- `frontend-streamlit/` — Original v1 Streamlit frontend (available via `docker compose --profile streamlit up`).

## Verification Commands

```bash
# Backend unit & API tests
cd backend && python -m pytest tests/ -v

# Deterministic adversarial SQL & fast-path router eval
cd backend && python -m evaluation.run_guardrail_eval

# Frontend TypeScript check & production build
cd frontend && npm run typecheck && npm run build

# Docker Compose config validation
docker compose config
```

## Non-Negotiable Engineering Rules

1. **Read-only guarantee:** Never weaken `app/services/sql_safety.py`. All new SQL execution paths must pass `validate_sql()`.
2. **State contract compatibility:** Preserve existing keys in `AgentState` and `DEFAULT_STATE` (`app/agents/state.py`).
3. **Graceful fallbacks:** Keep remote Qdrant, PostgreSQL, and PydanticAI provider fallbacks intact so unit tests and CI run cleanly without API keys or external services.
4. **Honest metrics:** Never hardcode fabricated benchmark numbers in docs — generate them from `evaluation/run_guardrail_eval.py` or `evaluation/evaluate.py`.
