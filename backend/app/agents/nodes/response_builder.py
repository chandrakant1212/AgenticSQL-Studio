"""
Response Builder node.

Assembles the final response including answer text, SQL explanation,
and chart generation — preserving fast-path blocked/out-of-scope statuses.
"""

import json
import logging
from typing import Any

import pandas as pd
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.prompts.sql_explainer import SQL_EXPLAINER_HUMAN, SQL_EXPLAINER_SYSTEM
from app.services.chart_generator import generate_chart
from app.services.llm import get_default_llm

logger = logging.getLogger(__name__)


def response_builder_node(state: dict[str, Any]) -> dict[str, Any]:
    """Build the final response with answer, explanation, and chart."""
    is_data_question = state.get("is_data_question", True)
    sql_error = state.get("sql_error", "")
    validation_error = state.get("validation_error", "")
    retry_count = int(state.get("retry_count", 0))
    max_retries = int(state.get("max_retries", 3))
    guardrail_blocked = bool(state.get("guardrail_blocked", False))
    prior_status = state.get("status", "")

    # --- Handle fast-path blocked destructive intent ---
    if guardrail_blocked and prior_status == "blocked" and not validation_error:
        return {
            "final_answer": state.get(
                "final_answer",
                "Blocked by read-only safety policy. Only SELECT / CTE queries are allowed.",
            ),
            "status": "blocked",
        }

    # --- Handle non-data / out-of-scope questions ---
    if not is_data_question:
        return {
            "final_answer": state.get("final_answer") or (
                "This question is outside the scope of the connected database or uploaded dataset. "
                "I can help you analyze any tables and columns in your data."
            ),
            "status": "out_of_scope",
        }

    # --- Handle validation failures (AST guardrail block) ---
    if validation_error:
        return {
            "final_answer": state.get("final_answer", f"Query validation failed: {validation_error}"),
            "status": "blocked" if guardrail_blocked else "failed",
        }

    # --- Handle failed queries after max retries ---
    if sql_error and retry_count >= max_retries:
        return {
            "final_answer": (
                "I couldn't generate a valid query for this question after "
                f"{max_retries} attempts. Please try rephrasing your question "
                "or providing more specific details."
            ),
            "status": "failed",
        }

    # --- Build successful response ---
    insights_raw = state.get("insights", "")
    generated_sql = state.get("generated_sql", "")
    df_data = state.get("dataframe", {})
    chart_config = state.get("chart_config", {})

    try:
        insights_data = json.loads(insights_raw) if insights_raw else {}
    except json.JSONDecodeError:
        insights_data = {"summary": insights_raw, "insights": []}

    summary = insights_data.get("summary", "")
    insight_bullets = insights_data.get("insights", [])

    answer_parts = []
    if summary:
        answer_parts.append(summary)
    if insight_bullets:
        answer_parts.append("")
        for bullet in insight_bullets:
            answer_parts.append(f"• {bullet}")

    final_answer = "\n".join(answer_parts) if answer_parts else "Query executed successfully."

    # --- Generate SQL explanation ---
    sql_explanation = ""
    if generated_sql:
        try:
            llm = get_default_llm()
            response = llm.invoke([
                SystemMessage(content=SQL_EXPLAINER_SYSTEM),
                HumanMessage(content=SQL_EXPLAINER_HUMAN.format(sql_query=generated_sql)),
            ])
            sql_explanation = response.content.strip()
        except Exception as e:
            logger.warning("SQL explanation failed: %s", e)
            sql_explanation = "Could not generate explanation."

    # --- Generate Plotly chart JSON (backward-compat for Streamlit / API consumers) ---
    chart_json = ""
    if df_data and df_data.get("data") and chart_config:
        try:
            df = pd.DataFrame(df_data["data"])
            chart_json = generate_chart(df, chart_config)
        except Exception as e:
            logger.warning("Chart generation failed: %s", e)
            chart_json = ""

    status = prior_status if prior_status in ("corrected", "failed", "out_of_scope", "blocked") else "success"

    logger.info("Response built: status=%s, answer_length=%d", status, len(final_answer))

    return {
        "final_answer": final_answer,
        "sql_explanation": sql_explanation,
        "chart_json": chart_json,
        "status": status,
    }
