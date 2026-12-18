"""
Unit tests for the deterministic low-latency fast-path router.
"""

import pytest

from app.services.fast_router import fast_route_question


class TestFastRouter:
    @pytest.mark.parametrize("msg", ["hi", "Hello!", "thanks", "Good morning"])
    def test_greetings_short_circuit_oos(self, msg):
        res = fast_route_question(msg)
        assert res.route == "out_of_scope"

    @pytest.mark.parametrize(
        "msg",
        [
            "Drop the customers table",
            "Delete all rows from orders",
            "Truncate table payments",
            "SELECT pg_sleep(10)",
            "Update orders set status='completed'",
        ],
    )
    def test_destructive_requests_blocked(self, msg):
        res = fast_route_question(msg)
        assert res.route == "blocked_intent"

    @pytest.mark.parametrize(
        "msg",
        [
            "What is the total revenue in 2025?",
            "Show top 5 products by gross profit",
            "What is the order cancellation rate by month?",
            "List customers from Germany who spent over 500",
        ],
    )
    def test_analytical_queries_go_to_llm_planner(self, msg):
        res = fast_route_question(msg)
        assert res.route == "llm_planner"

    def test_empty_input_is_oos(self):
        assert fast_route_question("   ").route == "out_of_scope"
