"""
Unit tests for persistent AuditStore (SQLite backend).
"""

from app.services.audit_store import AuditStore


class TestAuditStore:
    def test_record_and_fetch_trace(self, tmp_path):
        db_file = tmp_path / "audit_test.db"
        store = AuditStore(db_url=f"sqlite:///{db_file.as_posix()}")

        store.record_trace({
            "trace_id": "tr_abc123",
            "session_id": "sess_1",
            "question": "Top 5 products by revenue?",
            "status": "corrected",
            "routing_path": "llm_planner",
            "retrieval_mode": "qdrant_memory",
            "relevant_tables": ["products", "order_items"],
            "matched_metrics": [{"id": "total_revenue", "name": "Total Revenue"}],
            "final_sql": "SELECT product_name, SUM(unit_price * quantity) AS rev FROM order_items JOIN products USING (product_id) GROUP BY 1 LIMIT 5;",
            "sql_attempts": [
                {"attempt": 1, "sql": "SELECT bad FROM products", "validator_passed": True, "execution_error": "column bad does not exist"},
                {"attempt": 2, "sql": "SELECT product_name FROM products LIMIT 5", "validator_passed": True, "row_count": 5},
            ],
            "node_traces": [
                {"node": "query_planner", "status": "ok", "duration_ms": 12.4, "detail": "qdrant_memory"},
            ],
            "guardrail": {"is_valid": True, "engine": "sqlglot_ast"},
            "guardrail_blocked": False,
            "retry_count": 1,
            "total_rows": 5,
            "total_latency_ms": 842.5,
            "answer_preview": "Top 5 products returned.",
        })

        fetched = store.get_trace("tr_abc123")
        assert fetched is not None
        assert fetched["status"] == "corrected"
        assert len(fetched["sql_attempts"]) == 2
        assert fetched["retry_count"] == 1

        stats = store.get_summary_stats()
        assert stats["total_runs"] == 1
        assert stats["self_corrected_runs"] == 1
        assert stats["success_rate"] == 100.0
