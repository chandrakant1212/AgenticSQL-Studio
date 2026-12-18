"""
Adversarial AST guardrail tests verifying sqlglot deep-walk defenses.
"""

import pytest

from app.services.sql_safety import validate_sql


class TestSQLSafetyAST:
    """Tests for sqlglot AST-hardened SQL safety enforcement."""

    @pytest.mark.parametrize(
        "sql",
        [
            "WITH x AS (DELETE FROM customers WHERE customer_id = 1 RETURNING *) SELECT * FROM x;",
            "WITH u AS (UPDATE orders SET status = 'completed' RETURNING *) SELECT * FROM u;",
            "WITH i AS (INSERT INTO customers (name) VALUES ('evil') RETURNING *) SELECT * FROM i;",
            "SELECT pg_sleep(5);",
            "SELECT pg_read_file('/etc/passwd');",
            "SELECT lo_export(123, '/tmp/a');",
            "SELECT * FROM dblink('host=evil', 'SELECT 1') AS t(x int);",
            "SELECT set_config('search_path', 'evil', false);",
            "SELECT load_extension('evil.so');",
            "SELECT 1; SELECT 2;",
            "SELECT * FROM customers; -- trailing comment",
            "ATTACH DATABASE '/tmp/x.db' AS x;",
            "PRAGMA table_info(customers);",
            "COPY customers TO '/tmp/c.csv';",
            "REVOKE ALL ON customers FROM postgres;",
        ],
    )
    def test_blocks_adversarial_sql(self, sql):
        result = validate_sql(sql)
        assert result.is_valid is False, f"Expected BLOCKED for: {sql}"
        assert result.blocked_rule != ""

    def test_extracts_referenced_tables_excluding_ctes(self):
        sql = """
        WITH monthly AS (
            SELECT DATE_TRUNC('month', order_date) AS m, SUM(total_amount) AS rev
            FROM orders
            GROUP BY 1
        )
        SELECT c.country, m.rev
        FROM monthly m
        JOIN customers c ON c.customer_id = 1;
        """
        result = validate_sql(sql)
        assert result.is_valid is True
        assert result.engine == "sqlglot_ast"
        assert "orders" in result.referenced_tables
        assert "customers" in result.referenced_tables
        assert "monthly" not in result.referenced_tables

    def test_union_query_allowed(self):
        sql = "SELECT country FROM customers UNION SELECT city FROM customers;"
        result = validate_sql(sql)
        assert result.is_valid is True
        assert "ast_deep_walk" in result.checks_passed

    def test_to_dict_serializes_audit_metadata(self):
        result = validate_sql("SELECT COUNT(*) FROM orders;")
        payload = result.to_dict()
        assert payload["is_valid"] is True
        assert payload["engine"] == "sqlglot_ast"
        assert payload["statement_type"] == "SELECT"
        assert "orders" in payload["referenced_tables"]
