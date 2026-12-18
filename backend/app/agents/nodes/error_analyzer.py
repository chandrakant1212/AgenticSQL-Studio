"""
SQL Error Analyzer node.

Diagnoses SQL execution errors using PydanticAI structured outputs (with
LangChain fallback) and records the diagnosis onto `sql_attempts`.
"""

import json
import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.prompts.error_analyzer import (
    ERROR_ANALYZER_HUMAN,
    ERROR_ANALYZER_SYSTEM,
)
from app.services.llm import get_default_llm
from app.services.pydantic_agents import diagnose_error_structured

logger = logging.getLogger(__name__)


def error_analyzer_node(state: dict[str, Any]) -> dict[str, Any]:
    """Analyze a SQL execution error and attach structured diagnosis."""
    failed_sql = state.get("generated_sql", "")
    error_message = state.get("sql_error", "")
    schema_context = state.get("relevant_schema", "")
    attempts = [dict(a) for a in state.get("sql_attempts", [])]

    logger.info("Analyzing SQL error: %s", error_message[:200])

    system_content = ERROR_ANALYZER_SYSTEM.format(schema_context=schema_context)
    human_content = ERROR_ANALYZER_HUMAN.format(
        failed_sql=failed_sql,
        error_message=error_message,
    )

    structured = diagnose_error_structured(system_content, human_content)
    if structured is not None:
        analysis = structured.model_dump()
        error_analysis = json.dumps(analysis)
    else:
        llm = get_default_llm()
        try:
            response = llm.invoke([
                SystemMessage(content=system_content),
                HumanMessage(content=human_content),
            ])
            response_text = response.content.strip()
            if response_text.startswith("```"):
                response_text = response_text.split("```")[1]
                if response_text.startswith("json"):
                    response_text = response_text[4:]
                response_text = response_text.strip()

            analysis = json.loads(response_text)
            error_analysis = json.dumps(analysis)
        except (json.JSONDecodeError, Exception) as e:
            logger.warning("Error analysis parsing failed: %s", e)
            analysis = {
                "error_type": "unknown",
                "root_cause": error_message,
                "fix_suggestion": "Review the SQL query and schema",
            }
            error_analysis = json.dumps(analysis)

    if attempts:
        attempts[-1]["error_analysis"] = (
            f"[{analysis.get('error_type', 'unknown')}] {analysis.get('root_cause', '')}"
        )[:300]

    logger.info(
        "Error analysis: type=%s, cause=%s",
        analysis.get("error_type", "unknown"),
        str(analysis.get("root_cause", "unknown"))[:100],
    )

    return {
        "error_analysis": error_analysis,
        "sql_attempts": attempts,
    }
