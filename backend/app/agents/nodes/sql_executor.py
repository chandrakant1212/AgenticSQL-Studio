"""
SQL Executor node.

Executes AST-validated SQL against the read-only PostgreSQL connection (or
ephemeral per-session SQLite DB for uploaded CSVs) and records outcomes into
`sql_attempts` for auditability and self-correction diffs.
"""

import logging
import time
from typing import Any

import pandas as pd
from sqlalchemy import text

from app.config import get_settings
from app.database.connection import readonly_session

logger = logging.getLogger(__name__)


def _serialize_cell(value: Any) -> Any:
    """Convert Decimal / date / datetime / bytes cleanly for JSON & SSE streaming."""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "__float__") and type(value).__name__ == "Decimal":
        return float(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def sql_executor_node(state: dict[str, Any]) -> dict[str, Any]:
    """Execute validated SQL against the active database engine."""
    sql = state.get("validated_sql") or state.get("generated_sql", "")
    retry_count = int(state.get("retry_count", 0))
    attempts = [dict(a) for a in state.get("sql_attempts", [])]
    settings = get_settings()

    logger.info("Executing SQL (attempt %d): %s", retry_count + 1, sql[:200])

    start_time = time.time()

    try:
        session_id = state.get("session_id", "default")
        from app.database.session_db import get_session_db_manager

        db_mgr = get_session_db_manager()
        session_engine = db_mgr.get_engine(session_id)

        if session_engine is not None:
            from sqlalchemy.orm import Session

            db_context = Session(session_engine)
        else:
            db_context = readonly_session()

        with db_context as session:
            result = session.execute(text(sql))
            columns = list(result.keys())
            rows = result.fetchmany(settings.MAX_RESULT_ROWS)
            total_count = len(rows)

            query_result = [
                {col: _serialize_cell(val) for col, val in zip(columns, row)}
                for row in rows
            ]

            execution_time = time.time() - start_time
            logger.info("SQL execution successful: %d rows in %.3fs", total_count, execution_time)

            df = pd.DataFrame(query_result)
            df_data = {
                "columns": df.columns.tolist(),
                "data": df.to_dict(orient="records"),
                "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
                "shape": list(df.shape),
            }

            if attempts:
                attempts[-1]["row_count"] = total_count
                attempts[-1]["execution_time_ms"] = round(execution_time * 1000, 2)

            return {
                "query_result": query_result,
                "dataframe": df_data,
                "columns": columns,
                "execution_time": execution_time,
                "sql_error": "",
                "total_rows": total_count,
                "sql_attempts": attempts,
            }

    except Exception as e:
        execution_time = time.time() - start_time
        error_msg = str(e)

        logger.error("SQL execution failed (attempt %d): %s", retry_count + 1, error_msg)

        if attempts:
            attempts[-1]["execution_error"] = error_msg[:500]
            attempts[-1]["execution_time_ms"] = round(execution_time * 1000, 2)

        return {
            "sql_error": error_msg,
            "execution_time": execution_time,
            "retry_count": retry_count + 1,
            "sql_attempts": attempts,
        }
