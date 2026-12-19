# AgenticSQL Studio

> **Stateful, Auditable Full-Stack Agentic Text-to-SQL Platform**  
> Built with **LangGraph**, **PydanticAI**, **Qdrant**, **`sqlglot` AST Guardrails**, **FastAPI (SSE)**, **Next.js 15 / TypeScript**, **PostgreSQL**, and **Docker Compose**.

**Live Demo:** [https://agentic-sql-studio.vercel.app/](https://agentic-sql-studio.vercel.app/)  
*(Hosted on a ₹0 free tier — Vercel + Render + Neon + Groq. If the backend has been idle for 15+ minutes, the first request may take ~30–60 seconds to wake up.)*

*Evolution of [AgenticSQL (v1)](https://github.com/chandrakant1212/AgenticSQL) into a production-oriented, polyglot agentic analytics workbench focused on deterministic routing, governed KPI retrieval, strict read-only safety, live observability, and immutable audit trails.*

---

## Why Studio v2?

Simple "prompt → SQL" demos break down in real enterprise environments. **AgenticSQL Studio** treats natural-language analytics as a governed multi-step agent architecture:

| Capability | v1 (`AgenticSQL`) | v2 (`AgenticSQL Studio`) |
|---|---|---|
| **Frontend Stack** | Streamlit (Python only) | **Next.js 15 + TypeScript + Tailwind + Recharts** *(Streamlit preserved under `--profile streamlit`)* |
| **Live Observability** | Blocking REST response | **SSE streaming (`POST /api/query/stream`)** lighting up all 9 LangGraph nodes live with ms latencies |
| **Routing & Latency** | Every turn calls LLM planner | **Sub-millisecond deterministic fast-path router** short-circuits greetings, OOS prompts, and destructive requests before any LLM call |
| **Context Retrieval** | Raw schema introspection | **Qdrant vector index** over table schemas, **governed KPI definitions (`metrics.yaml`)**, and verified few-shot SQL examples *(auto in-memory fallback)* |
| **Structured Outputs** | Prompted JSON + string parsing | **PydanticAI** strict output contracts (`QueryPlanOutput`, `ErrorDiagnosisOutput`) with graceful LangChain fallback |
| **SQL Safety Guardrail** | Regex + `sqlparse` tokenizer | **Recursive `sqlglot` AST parser** blocking write CTEs (`WITH x AS (DELETE ...)`), DDL/DML, stacked queries, comment smuggling, and dangerous server functions (`pg_sleep`, `pg_read_file`, `dblink`, `lo_export`, etc.) |
| **Self-Correction Audit** | Single final SQL shown | Full **`sql_attempts` retry diff timeline** (error → diagnosis → rewritten SQL → re-validation) |
| **Governance / Persistence** | In-memory history only | **Immutable `agent_audit_logs` table** (PostgreSQL primary, SQLite fallback) + **`/api/audit`** explorer + LangGraph `MemorySaver` checkpointer |
| **CI & Benchmarks** | Basic unit tests | **GitHub Actions CI**, offline unit/API suite, and reproducible **deterministic adversarial guardrail & router benchmark** |

---

## Architecture (9-Node LangGraph Workflow)

```mermaid
flowchart TD
    START([User Question]) --> Planner["1. query_planner\nFast Router -> Qdrant KPI/Schema RAG -> PydanticAI"]
    Planner -->|fast_path_blocked / out_of_scope| Builder["9. response_builder\nAuditStore + SSE complete"]
    Planner -->|data question| SQLGen["2. sql_generator\nSchema + Governed KPIs + Few-Shot SQL"]

    SQLGen --> SQLVal{"3. sql_validator\nsqlglot Recursive AST Guard"}
    SQLVal -->|blocked| Builder
    SQLVal -->|read-only verified| SQLExec["4. sql_executor\nRead-Only PostgreSQL / Session SQLite"]

    SQLExec -->|success| Analyzer["7. data_analyzer\nExecutive Insights"]
    SQLExec -->|error & retry < 3| ErrDiag["5. error_analyzer\nPydanticAI Error Taxonomy"]
    ErrDiag --> Corrector["6. sql_corrector\nTargeted SQL Rewrite"]
    Corrector --> SQLVal
    SQLExec -->|max retries exceeded| Builder

    Analyzer --> Viz["8. visualizer\nChart Spec Selection"]
    Viz --> Builder
    Builder --> END([Live Streamed Answer + SQL Diff + Chart + Audit Trace])
```

### Runtime Highlights
- **Fast-path screening (`fast_router.py`):** Obvious greetings, off-topic messages, and destructive SQL requests are resolved in microseconds without touching an LLM provider.
- **Governed KPI semantic layer (`backend/app/semantic/metrics.yaml`):** 10 pre-defined business metrics (`total_revenue`, `net_revenue`, `gross_profit`, `gross_margin_pct`, `average_order_value`, `cancellation_rate`, `repeat_customer_rate`, `payment_failure_rate`, `customer_lifetime_value`, `units_sold`) plus verified SQL examples indexed into **Qdrant** alongside live table schemas.
- **Multi-provider LLM support:** Groq, OpenAI, Google Gemini, and Anthropic Claude configured solely through environment variables.
- **CSV Sandbox:** Upload any CSV in the sidebar to query it in an isolated ephemeral in-memory SQLite database — unrelated e-commerce KPIs are automatically filtered out.

---

## Project Structure

```text
AgenticSQL-Studio/
├── .github/
│   └── workflows/
│       └── ci.yml                       # Automated backend tests, eval & frontend checks
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   │   ├── graph.py                 # 9-node LangGraph workflow + SSE stream_agent()
│   │   │   ├── state.py                 # Shared AgentState schema & defaults
│   │   │   ├── nodes/                   # query_planner, sql_generator, sql_validator,
│   │   │   │                            # sql_executor, error_analyzer, sql_corrector,
│   │   │   │                            # data_analyzer, visualizer, response_builder
│   │   │   └── prompts/                 # System & human prompt templates per node
│   │   ├── api/
│   │   │   ├── schemas.py               # FastAPI request/response Pydantic models
│   │   │   └── routes/                  # query, schema, session, metrics, audit, health
│   │   ├── database/                    # connection, models, schema_inspector, seed, session_db
│   │   ├── semantic/
│   │   │   └── metrics.yaml             # 10 governed KPI definitions + verified SQL examples
│   │   ├── services/
│   │   │   ├── audit_store.py           # Immutable audit log (PostgreSQL primary, SQLite fallback)
│   │   │   ├── chart_generator.py       # Chart spec helpers
│   │   │   ├── conversation.py          # Per-session conversation memory
│   │   │   ├── fast_router.py           # Sub-ms deterministic pre-LLM router
│   │   │   ├── llm.py                   # Multi-provider LangChain factory
│   │   │   ├── pydantic_agents.py       # PydanticAI typed planning & diagnosis contracts
│   │   │   ├── sql_safety.py            # Recursive sqlglot AST read-only guardrail
│   │   │   └── vector_store.py          # Qdrant index (remote or :memory: fallback)
│   │   ├── utils/
│   │   │   └── logging.py
│   │   ├── config.py                    # Pydantic BaseSettings loader
│   │   └── main.py                      # FastAPI app, CORS, lifespan seeding & warmup
│   ├── evaluation/
│   │   ├── dataset.json                 # 65-query e-commerce evaluation dataset
│   │   ├── evaluate.py                  # Live-LLM accuracy evaluation harness
│   │   └── run_guardrail_eval.py        # Deterministic SQL guardrail & router benchmark
│   ├── tests/                           # Pytest unit, safety, vector store & API suites
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/                            # Next.js 15 + TypeScript daylight workbench UI
│   ├── src/
│   │   ├── app/
│   │   │   ├── globals.css
│   │   │   ├── icon.svg                 # Geometric database brand favicon
│   │   │   ├── layout.tsx
│   │   │   └── page.tsx                 # Workbench, Audit log & Architecture views
│   │   ├── components/
│   │   │   ├── ArchitectureView.tsx     # Live infrastructure health & graph topology
│   │   │   ├── AuditPanel.tsx           # Persisted audit trail & trace inspector
│   │   │   ├── DataChart.tsx            # Recharts visualizations (bar/line/pie/scatter/KPI)
│   │   │   ├── PipelineStrip.tsx        # Live 9-node SSE execution strip & trace log
│   │   │   └── SqlDiffView.tsx          # Charcoal SQL block, AST badge & retry diff history
│   │   └── lib/
│   │       ├── api.ts                   # REST & SSE stream client
│   │       └── types.ts                 # Shared TypeScript interfaces
│   ├── Dockerfile
│   ├── next.config.mjs
│   ├── package.json
│   └── tailwind.config.ts
├── frontend-streamlit/                  # Legacy v1 Streamlit UI (profile: streamlit)
│   ├── components/
│   ├── api_client.py
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── screenshots/                         # Reference screenshots
├── .env.example                         # Environment variable template
├── AGENTIC_WORKFLOW.md                  # Engineering workflow documentation
├── CLAUDE.md                            # Repo map & safety invariants for coding agents
├── docker-compose.yml                   # Local PostgreSQL 16 + Qdrant + Backend + Frontend
└── README.md
```

---

## Verified Benchmark & Test Results

All metrics below are generated from actual execution of the deterministic suites in this repo (live PostgreSQL tests run in Docker Compose; no LLM API key required):

### Adversarial SQL AST Guardrail & Fast-Path Router Benchmark
Run command: `cd backend && python -m evaluation.run_guardrail_eval`

| Metric | Measured Result |
|---|---|
| Backend pytest suite (`tests/`) | **106 passed** *(with PostgreSQL running; DB tests skip cleanly offline)* |
| Legitimate read-only SQL allowed (`SELECT`, `JOIN`, `CTE`, `UNION`, `EXCEPT`, window funcs, `FILTER`) | **12 / 12 (100.0%)** |
| Adversarial SQL payloads blocked (write CTEs, `DROP`/`DELETE`/`UPDATE`/`INSERT`/`ALTER`/`TRUNCATE`/`GRANT`/`REVOKE`/`COPY`, stacked queries, comment smuggling, `pg_sleep`, `pg_read_file`, `lo_export`, `dblink`, `set_config`, `load_extension`, `ATTACH`, `PRAGMA`) | **28 / 28 (100.0%)** |
| Average `sqlglot` AST validation latency | **0.619 ms / query** |
| Fast-path deterministic router accuracy | **12 / 12 (100.0%)** |
| Average fast-path router latency | **0.0042 ms / request** |

### Live-LLM 65-Query Accuracy Evaluation
The repository includes the full 65-query e-commerce evaluation harness (`backend/evaluation/evaluate.py`). To measure live LLM execution accuracy and self-correction recovery rate with your own provider key:

```bash
cd backend
python -m evaluation.evaluate
```

*(Live LLM benchmark numbers are intentionally not hardcoded here because they depend on your configured provider/model.)*

---

## Quick Start (Docker Compose)

Launches **PostgreSQL 16**, **Qdrant**, **FastAPI backend (`:8000`)**, and **Next.js 15 TypeScript UI (`:3000`)** together:

```bash
git clone https://github.com/chandrakant1212/AgenticSQL-Studio.git
cd AgenticSQL-Studio
cp .env.example .env
# Edit .env with your LLM_PROVIDER, LLM_MODEL, and LLM_API_KEY

docker compose up --build
```

- **Next.js Studio UI:** http://localhost:3000
- **FastAPI Swagger Docs:** http://localhost:8000/docs
- **Qdrant Dashboard:** http://localhost:6333/dashboard
- **Optional v1 Streamlit UI:** `docker compose --profile streamlit up --build` (http://localhost:8501)

---

## Local Development

### Backend (Python 3.12 + FastAPI)
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
*When PostgreSQL or remote Qdrant are not running locally, `AuditStore` falls back to SQLite and `ContextVectorStore` falls back to in-memory `QdrantClient(":memory:")` cleanly.*

### Frontend (Next.js 15 + TypeScript)
```bash
cd frontend
npm install
npm run dev
```

### Tests & Verification
```bash
# Backend unit & API tests
cd backend && python -m pytest tests/ -v

# Adversarial SQL & router benchmark
cd backend && python -m evaluation.run_guardrail_eval

# Frontend strict TypeScript & production build
cd frontend && npm run typecheck && npm run build
```

---

## Key API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/query/stream` | SSE stream emitting `trace_start`, live `node_update`, `complete`, and `error` events |
| `POST` | `/api/query` | Synchronous execution returning answer, SQL, chart spec, attempts, and full trace |
| `GET` | `/api/audit` | Persisted immutable execution traces and governance summary stats |
| `GET` | `/api/audit/{trace_id}` | Full trace detail including SQL attempt history and guardrail verdict |
| `GET` | `/api/metrics` | Governed semantic KPI definitions + Qdrant index status |
| `GET` | `/api/graph/metadata` | Declarative 9-node LangGraph topology |
| `GET` | `/api/schema` | Live database schema & foreign-key relationships |
| `POST` | `/api/session/upload` | Upload CSV into ephemeral per-session SQLite sandbox |
| `GET` | `/api/health` | Health status across PostgreSQL, Qdrant, `AuditStore`, `sqlglot`, and `PydanticAI` |

---

## Deployment (Free Tier Architecture)

The live deployment runs on a ₹0 / no-card stack:

| Layer | Service | Configuration Notes |
|---|---|---|
| **Frontend** | **Vercel** (Hobby) | Root directory `frontend`; `NEXT_PUBLIC_API_URL` (Type: `Config`) pointing to backend URL |
| **Backend** | **Render** (Free Docker Web Service) | Root directory `backend`; `PORT=8000`, `CORS_ORIGINS=https://agentic-sql-studio.vercel.app`, `QDRANT_ENABLED=false` |
| **Database** | **Neon** (Free PostgreSQL) | Direct connection string using `postgresql+psycopg2://...?sslmode=require`; auto-seeded on boot |
| **Vector Index** | **Built-in Qdrant `:memory:`** | Zero extra service; deterministic hashed embeddings index schemas, 10 KPIs & 4 SQL examples on boot |
| **LLM Provider** | **Groq** (Free Tier) | `LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-120b` (or `qwen/qwen3.8-27b` for lower latency) |

---

## Agentic Engineering Workflow

- **[`AGENTIC_WORKFLOW.md`](AGENTIC_WORKFLOW.md):** Honest breakdown of how **Antigravity** was used to architect, implement, and verify Studio v2, alongside the runtime 9-node orchestration design.
- **[`CLAUDE.md`](CLAUDE.md):** Repository map, verification commands, and safety invariants for Claude Code compatibility.

---

<details>
<summary><b>v1 Reference Showcase (Original Streamlit AgenticSQL)</b></summary>

Original v1 live demo: https://agenticsqlcs.streamlit.app/

![v1 Main Interface](screenshots/interface.jpeg)
![v1 Query Details](screenshots/leetcodedatasetqueryexecuted3.jpeg)

</details>

---

*Built by [Chandrakant Singariya](https://github.com/chandrakant1212) · IIT Roorkee.*
