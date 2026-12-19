"""
SQL Generator node.

Generates read-only PostgreSQL/SQLite SQL using dynamically selected schema
context plus Qdrant-retrieved governed KPI definitions and reference SQL examples.
"""

import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.prompts.sql_generator import SQL_GENERATOR_HUMAN, SQL_GENERATOR_SYSTEM
from app.services.llm import get_default_llm

logger = logging.getLogger(__name__)


def _strip_sql_fences(raw_sql: str) -> str:
    cleaned = raw_sql.strip()
    if cleaned.startswith("```"):
        lines = [line for line in cleaned.split("\n") if not line.strip().startswith("```")]
        cleaned = "\n".join(lines).strip()
    if cleaned.lower().startswith("sql\n"):
        cleaned = cleaned[4:].strip()
    return cleaned


def sql_generator_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    Generate SQL from the user's question, schema context, and semantic KPI context.
    """
    question = state["user_question"]
    schema_context = state.get("relevant_schema", "")
    semantic_context = state.get("semantic_context", "")
    conversation_history = state.get("conversation_history", [])

    combined_context = schema_context
    if semantic_context:
        combined_context = f"{schema_context}\n\n{semantic_context}"

    logger.info("SQL generator processing: %s", question[:100])

    conversation_context = ""
    if conversation_history:
        recent = conversation_history[-6:]
        lines = [f"{msg.get('role', 'user')}: {msg.get('content', '')}" for msg in recent]
        conversation_context = "Recent conversation:\n" + "\n".join(lines)

    from app.database.session_db import get_session_db_manager

    session_id = state.get("session_id", "default")
    session_engine = get_session_db_manager().get_engine(session_id)
    dialect = "SQLite" if (session_engine is not None and session_engine.dialect.name == "sqlite") else "PostgreSQL"

    llm = get_default_llm()
    system_msg = SystemMessage(
        content=SQL_GENERATOR_SYSTEM.format(
            schema_context=combined_context,
            dialect=dialect,
        )
    )
    human_msg = HumanMessage(
        content=SQL_GENERATOR_HUMAN.format(
            question=question,
            conversation_context=conversation_context,
        )
    )

    response = llm.invoke([system_msg, human_msg])
    generated_sql = _strip_sql_fences(response.content)

    logger.info("Generated SQL: %s", generated_sql[:200])

    return {
        "generated_sql": generated_sql,
    }
