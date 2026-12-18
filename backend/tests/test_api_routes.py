"""
API endpoint contract tests (no external DB or LLM API key required).
"""

from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import audit, metrics, query


def _make_test_app() -> FastAPI:
    app = FastAPI()
    app.include_router(query.router)
    app.include_router(audit.router)
    app.include_router(metrics.router)
    return app


def test_metrics_endpoint():
    client = TestClient(_make_test_app())
    resp = client.get("/api/metrics")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["metrics"]) >= 8
    assert "vector_store" in body


def test_graph_metadata_endpoint():
    client = TestClient(_make_test_app())
    resp = client.get("/api/graph/metadata")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["nodes"]) == 9
    assert any(n["id"] == "sql_validator" for n in body["nodes"])


def test_query_stream_sse_format():
    async def fake_stream(question: str, session_id: str = "default"):
        yield {"event": "trace_start", "data": {"trace_id": "tr_1", "session_id": session_id, "question": question}}
        yield {"event": "node_update", "data": {"node": "query_planner", "status": "ok", "duration_ms": 5.0, "detail": "ok"}}
        yield {
            "event": "complete",
            "data": {
                "trace_id": "tr_1",
                "final_answer": "Revenue is 100.",
                "generated_sql": "SELECT 100 AS revenue;",
                "status": "success",
                "routing_path": "llm_planner",
                "query_result": [{"revenue": 100}],
                "columns": ["revenue"],
                "total_rows": 1,
                "node_traces": [{"node": "query_planner", "status": "ok", "duration_ms": 5.0, "detail": "ok"}],
            },
        }

    with patch("app.api.routes.query.stream_agent", fake_stream):
        client = TestClient(_make_test_app())
        resp = client.post("/api/query/stream", json={"question": "total revenue", "session_id": "test"})
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        text = resp.text
        assert "event: trace_start" in text
        assert "event: node_update" in text
        assert "event: complete" in text
        assert '"trace_id": "tr_1"' in text
