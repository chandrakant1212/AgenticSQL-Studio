# Agentic Development & Runtime Orchestration Workflow

This document distinguishes honestly between:
1. **How AgenticSQL Studio v2 was engineered** using **Antigravity** (development-time orchestration).
2. **How AgenticSQL Studio v2 executes autonomously** at runtime (production agent architecture).

---

## 1. Development-Time Workflow (Built with Antigravity)

This repository (`AgenticSQL-Studio`) was evolved from the original `AgenticSQL` v1 repo using **Antigravity** in a structured, verification-first workflow:

1. **Audit & Gap Analysis:** Inspected the v1 LangGraph workflow, `sql_safety.py` tokenizer checks, FastAPI routes, Streamlit UI, and existing unit tests against production agentic system requirements (polyglot Python + TS/Next.js stack, vector-backed semantic KPIs, typed outputs, true AST safety, live observability, and audit persistence).
2. **Isolated Branching:** Cloned `AgenticSQL` and created `AgenticSQL-Studio` separately so the original v1 repo remains intact.
3. **Backend Architecture Upgrades:**
   - Hardened `sql_safety.py` with recursive `sqlglot` AST parsing and dangerous function blocking.
   - Added `fast_router.py` for deterministic sub-millisecond short-circuiting of greetings and destructive intents before calling any LLM.
   - Added `app/semantic/metrics.yaml` + `vector_store.py` backed by **Qdrant** (`qdrant-client`) with automatic in-memory fallback.
   - Added `pydantic_agents.py` using **PydanticAI** structured output contracts (`QueryPlanOutput`, `ErrorDiagnosisOutput`) with graceful fallback to LangChain.
   - Added `audit_store.py` (`AgentAuditLog` via SQLAlchemy) + SSE streaming endpoint (`POST /api/query/stream`) + `/api/audit`, `/api/metrics`, and `/api/graph/metadata`.
4. **Frontend Build:** Built a new **Next.js 15 + TypeScript + Tailwind + Recharts** live-trace console displaying the 9-node execution strip, AST guardrail badge, self-correction SQL attempt history/diff, governed KPI browser, and persisted audit trail viewer.
5. **Automated Verification:** Added unit tests (`test_sql_safety_ast.py`, `test_fast_router.py`, `test_vector_store.py`, `test_audit_store.py`, `test_api_routes.py`), a deterministic adversarial guardrail benchmark (`evaluation/run_guardrail_eval.py`), and a GitHub Actions CI workflow (`.github/workflows/ci.yml`), then verified `pytest`, `run_guardrail_eval`, `tsc --noEmit`, `next build`, and `docker compose config`.

> A companion `CLAUDE.md` is also included for drop-in compatibility with Claude Code workflows.

---

## 2. Runtime Agentic Architecture (9-Node LangGraph + Safeguards)

```
User Question
   │
   ▼
[1. query_planner]
   ├── Fast Deterministic Router (<1 ms): blocks destructive intent & short-circuits OOS
   ├── Qdrant Hybrid Retrieval: top-K tables + governed KPIs + verified SQL examples
   └── PydanticAI QueryPlanOutput (LangChain fallback)
   │
   ▼
[2. sql_generator] ──► schema + KPI formulas + few-shot SQL
   │
   ▼
[3. sql_validator] ──► sqlglot AST recursive walk (read-only, no write CTEs, no pg_sleep/file I/O)
   │    ├── blocked ──► [9. response_builder] ──► AuditStore
   │    └── valid
   ▼
[4. sql_executor]  ──► Read-only PostgreSQL (or per-session SQLite for CSV uploads)
   │    ├── error & retry < 3 ──► [5. error_analyzer (PydanticAI)] ──► [6. sql_corrector] ──► back to [3. sql_validator]
   │    └── success
   ▼
[7. data_analyzer] ──► [8. visualizer] ──► [9. response_builder] ──► AuditStore + SSE `complete`
```

Every single step emits a live SSE event (`node_update`) with node name, status (`ok` / `retried` / `blocked` / `skipped`), latency in milliseconds, and summary detail, and every completed run is persisted as an immutable trace record in `agent_audit_logs`.
