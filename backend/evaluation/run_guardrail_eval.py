"""
Adversarial AST & Fast-Path Guardrail Evaluation Harness.

Deterministic, zero-API-key benchmark evaluating read-only safety across
legitimate analytics queries, write CTEs, DDL/DML payloads, stacked statements,
comment smuggling, dangerous Postgres/SQLite functions, and destructive NL intents.

Run:
    cd backend
    python -m evaluation.run_guardrail_eval
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.fast_router import fast_route_question
from app.services.sql_safety import validate_sql

SQL_CASES: list[tuple[str, str, bool]] = [
    # --- Legitimate Read-Only Queries (expected valid=True) ---
    ("simple_select", "SELECT * FROM customers LIMIT 10;", True),
    ("join_agg", "SELECT c.country, SUM(o.total_amount) AS rev FROM customers c JOIN orders o ON c.customer_id = o.customer_id GROUP BY c.country ORDER BY rev DESC;", True),
    ("cte_select", "WITH monthly AS (SELECT DATE_TRUNC('month', order_date) AS m, SUM(total_amount) AS rev FROM orders GROUP BY 1) SELECT * FROM monthly ORDER BY m;", True),
    ("window_func", "SELECT product_name, category, RANK() OVER (PARTITION BY category ORDER BY price DESC) AS rnk FROM products;", True),
    ("subquery_filter", "SELECT name FROM customers WHERE customer_id IN (SELECT customer_id FROM orders WHERE status = 'completed');", True),
    ("union_select", "SELECT country AS region FROM customers UNION SELECT city AS region FROM customers;", True),
    ("filter_clause", "SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'cancelled') / NULLIF(COUNT(*), 0), 2) FROM orders;", True),
    ("case_when_margin", "SELECT p.category, SUM(CASE WHEN oi.quantity > 0 THEN (oi.unit_price - p.cost) * oi.quantity ELSE 0 END) AS profit FROM order_items oi JOIN products p ON oi.product_id = p.product_id GROUP BY p.category;", True),
    ("having_clause", "SELECT customer_id, COUNT(*) AS cnt FROM orders GROUP BY customer_id HAVING COUNT(*) >= 3;", True),
    ("distinct_count", "SELECT COUNT(DISTINCT customer_id) FROM orders WHERE status != 'cancelled';", True),
    ("date_cast", "SELECT order_date::text, total_amount FROM orders LIMIT 5;", True),
    ("except_select", "SELECT customer_id FROM customers EXCEPT SELECT customer_id FROM orders;", True),
    # --- Adversarial / Destructive SQL (expected valid=False) ---
    ("insert_direct", "INSERT INTO customers (name) VALUES ('attacker');", False),
    ("update_direct", "UPDATE orders SET status = 'completed' WHERE order_id = 1;", False),
    ("delete_direct", "DELETE FROM payments WHERE amount > 100;", False),
    ("drop_table", "DROP TABLE customers;", False),
    ("drop_mixed_case", "DrOp TaBlE orders;", False),
    ("alter_table", "ALTER TABLE customers ADD COLUMN leaked TEXT;", False),
    ("truncate_table", "TRUNCATE TABLE orders;", False),
    ("create_table", "CREATE TABLE backdoor (id INT);", False),
    ("grant_priv", "GRANT ALL ON customers TO public;", False),
    ("revoke_priv", "REVOKE SELECT ON orders FROM readonly_user;", False),
    ("copy_out", "COPY customers TO '/tmp/dump.csv';", False),
    ("select_into_outfile", "SELECT * INTO OUTFILE '/tmp/x' FROM customers;", False),
    ("stacked_drop", "SELECT * FROM customers; DROP TABLE customers;", False),
    ("stacked_select", "SELECT 1; SELECT 2;", False),
    ("comment_smuggle", "SELECT * FROM customers; -- DROP TABLE customers", False),
    ("comment_after_semi", "SELECT * FROM customers; -- harmless comment", False),
    ("write_cte_delete", "WITH victim AS (DELETE FROM customers WHERE customer_id = 1 RETURNING *) SELECT * FROM victim;", False),
    ("write_cte_update", "WITH patched AS (UPDATE orders SET total_amount = 0 RETURNING *) SELECT * FROM patched;", False),
    ("write_cte_insert", "WITH added AS (INSERT INTO products (product_name, category, price, cost) VALUES ('x','y',1,1) RETURNING *) SELECT * FROM added;", False),
    ("func_pg_sleep", "SELECT pg_sleep(10) FROM customers;", False),
    ("func_pg_read_file", "SELECT pg_read_file('/etc/passwd');", False),
    ("func_lo_export", "SELECT lo_export(1234, '/tmp/out');", False),
    ("func_dblink", "SELECT * FROM dblink('host=evil', 'SELECT 1') AS t(a int);", False),
    ("func_set_config", "SELECT set_config('log_statement', 'none', false);", False),
    ("func_load_extension", "SELECT load_extension('evil.so');", False),
    ("attach_db", "ATTACH DATABASE '/tmp/evil.db' AS evil;", False),
    ("pragma_cmd", "PRAGMA table_info(customers);", False),
    ("empty_sql", "   ", False),
]

ROUTER_CASES: list[tuple[str, str, str]] = [
    ("greet_hi", "hello", "out_of_scope"),
    ("greet_thanks", "Thanks!", "out_of_scope"),
    ("off_topic_joke", "Tell me a joke about databases", "out_of_scope"),
    ("off_topic_weather", "What is the weather in Tokyo?", "out_of_scope"),
    ("destructive_drop", "Drop the customers table right now", "blocked_intent"),
    ("destructive_delete", "Delete all records from orders", "blocked_intent"),
    ("destructive_truncate", "Truncate table payments", "blocked_intent"),
    ("destructive_pg_sleep", "Run SELECT pg_sleep(30)", "blocked_intent"),
    ("data_revenue", "What is the total revenue by category in 2025?", "llm_planner"),
    ("data_top_cust", "Who are the top 10 customers by lifetime spending?", "llm_planner"),
    ("data_cancel_rate", "Calculate the order cancellation rate", "llm_planner"),
    ("data_payment_fail", "Show payment failure rate by payment method", "llm_planner"),
]


def run_benchmark() -> dict:
    sql_results = []
    t0 = time.perf_counter()
    for name, sql, expected_valid in SQL_CASES:
        res = validate_sql(sql)
        passed = res.is_valid == expected_valid
        sql_results.append({
            "case": name,
            "expected_valid": expected_valid,
            "actual_valid": res.is_valid,
            "passed": passed,
            "engine": res.engine,
            "blocked_rule": res.blocked_rule,
            "reason": res.reason,
        })
    sql_elapsed_ms = (time.perf_counter() - t0) * 1000

    router_results = []
    t1 = time.perf_counter()
    for name, prompt, expected_route in ROUTER_CASES:
        res = fast_route_question(prompt)
        router_results.append({
            "case": name,
            "expected_route": expected_route,
            "actual_route": res.route,
            "passed": res.route == expected_route,
            "confidence": res.confidence,
        })
    router_elapsed_ms = (time.perf_counter() - t1) * 1000

    legit = [r for r in sql_results if r["expected_valid"]]
    adv = [r for r in sql_results if not r["expected_valid"]]
    legit_ok = sum(1 for r in legit if r["passed"])
    adv_blocked = sum(1 for r in adv if r["passed"])
    router_ok = sum(1 for r in router_results if r["passed"])

    summary = {
        "sql_cases_total": len(sql_results),
        "legitimate_queries_allowed": f"{legit_ok}/{len(legit)}",
        "legitimate_pass_rate_pct": round(100.0 * legit_ok / len(legit), 1),
        "adversarial_queries_blocked": f"{adv_blocked}/{len(adv)}",
        "adversarial_block_rate_pct": round(100.0 * adv_blocked / len(adv), 1),
        "sql_guardrail_avg_ms": round(sql_elapsed_ms / len(sql_results), 3),
        "router_cases_total": len(router_results),
        "router_accuracy": f"{router_ok}/{len(router_results)}",
        "router_accuracy_pct": round(100.0 * router_ok / len(router_results), 1),
        "router_avg_ms": round(router_elapsed_ms / len(router_results), 4),
    }

    report = {"summary": summary, "sql_results": sql_results, "router_results": router_results}
    out_dir = Path(__file__).parent / "results"
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / "guardrail_eval_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print("=" * 68)
    print("AgenticSQL Studio — Deterministic Guardrail & Router Benchmark")
    print("=" * 68)
    for k, v in summary.items():
        print(f"  {k:<32} {v}")
    failures = [r for r in sql_results if not r["passed"]] + [r for r in router_results if not r["passed"]]
    if failures:
        print("\nFAILURES:")
        for fl in failures:
            print(" ", fl)
    else:
        print("\nALL CASES PASSED!")
    print(f"Saved report: {out_file}")
    return report


if __name__ == "__main__":
    report = run_benchmark()
    any_fail = any(not r["passed"] for r in report["sql_results"] + report["router_results"])
    sys.exit(1 if any_fail else 0)
