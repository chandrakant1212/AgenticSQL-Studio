"""
Unit tests for Qdrant vector context retrieval and governed KPI semantic layer.
"""

from app.services.vector_store import ContextVectorStore, load_semantic_layer


SAMPLE_TABLES = {
    "customers": "Table 'customers' with columns: customer_id, name, email, country, city, signup_date",
    "products": "Table 'products' with columns: product_id, product_name, category, price, cost",
    "orders": "Table 'orders' with columns: order_id, customer_id, order_date, status, total_amount",
    "order_items": "Table 'order_items' with columns: order_item_id, order_id, product_id, quantity, unit_price",
    "payments": "Table 'payments' with columns: payment_id, order_id, payment_method, payment_status, payment_date, amount",
}


class TestVectorStore:
    def test_loads_semantic_layer_yaml(self):
        semantic = load_semantic_layer()
        assert len(semantic["metrics"]) >= 8
        assert len(semantic["examples"]) >= 3

    def test_in_memory_qdrant_retrieves_relevant_kpis_and_tables(self):
        store = ContextVectorStore(in_memory=True, collection_name="test_ctx")
        ctx = store.retrieve_context("What is the gross profit margin by category?", SAMPLE_TABLES)
        assert ctx["mode"] in ("qdrant_memory", "lexical_fallback")
        table_names = [t["table_name"] for t in ctx["tables"]]
        assert "products" in table_names or "order_items" in table_names
        metric_ids = [m["id"] for m in ctx["metrics"]]
        assert "gross_profit" in metric_ids or "gross_margin_pct" in metric_ids

    def test_filters_out_kpis_for_unrelated_uploaded_csv(self):
        store = ContextVectorStore(in_memory=True, collection_name="test_csv_ctx")
        csv_tables = {"leetcode_dataset": "Table 'leetcode_dataset' with columns: id, title, difficulty, acceptance_rate"}
        ctx = store.retrieve_context("average acceptance rate by difficulty", csv_tables)
        assert ctx["tables"][0]["table_name"] == "leetcode_dataset"
        assert ctx["metrics"] == []
        assert ctx["examples"] == []

    def test_status_reports_counts(self):
        store = ContextVectorStore(in_memory=True, collection_name="test_status_ctx")
        status = store.get_status()
        assert status["metrics_count"] >= 8
        assert status["examples_count"] >= 3
