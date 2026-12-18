"""
SQL Validator node (AST-hardened).

Validates generated SQL for read-only safety using sqlglot AST parsing and
records the verdict onto `sql_attempts` for auditability and UI diffs.
"""

import logging
from typing import Any

from app.services.sql_safety import validate_sql

logger = logging.getLogger(__name__)


def sql_validator_node(state: dict[str, Any]) -> dict[str, Any]:
    """Validate generated SQL for safety before execution."""
    generated_sql = state.get("generated_sql", "")
    retry_count = int(state.get("retry_count", 0))
    attempts = list(state.get("sql_attempts", []))

    logger.info("Validating SQL (attempt %d): %s", retry_count + 1, generated_sql[:120])

    result = validate_sql(generated_sql)
    guardrail_dict = result.to_dict()

    attempt_record = {
        "attempt": retry_count + 1,
        "sql": result.cleaned_sql or generated_sql,
        "validator_passed": result.is_valid,
        "validator_engine": result.engine,
        "validation_error": result.reason,
        "blocked_rule": result.blocked_rule,
        "referenced_tables": result.referenced_tables,
        "execution_error": "",
        "error_analysis": "",
        "row_count": None,
        "execution_time_ms": None,
    }
    attempts.append(attempt_record)

    if result.is_valid:
        logger.info("SQL validation passed (%s)", result.engine)
        return {
            "sql_valid": True,
            "validated_sql": result.cleaned_sql,
            "validation_error": "",
            "guardrail_result": guardrail_dict,
            "guardrail_blocked": False,
            "sql_attempts": attempts,
        }

    logger.warning("SQL validation failed (%s): %s", result.blocked_rule, result.reason)
    return {
        "sql_valid": False,
        "validated_sql": "",
        "validation_error": result.reason,
        "guardrail_result": guardrail_dict,
        "guardrail_blocked": True,
        "sql_attempts": attempts,
        "status": "blocked",
        "final_answer": (
            "Blocked by AST safety guardrail before execution: "
            f"{result.reason}. Please rephrase your question as a read-only query."
        ),
    }
