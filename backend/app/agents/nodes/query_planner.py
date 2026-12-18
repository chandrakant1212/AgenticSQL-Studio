"""
Query Planner node.

1. Screens obvious greetings, off-topic prompts, and destructive intents in <1 ms
   via the deterministic fast-path router (no LLM call wasted).
2. Retrieves candidate tables, governed KPI definitions, and verified SQL examples
   from the Qdrant vector context store.
3. Plans the query using PydanticAI structured output (with LangChain fallback).
"""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.prompts.query_planner import QUERY_PLANNER_HUMAN, QUERY_PLANNER_SYSTEM
from app.config import get_settings
from app.database.schema_inspector import SchemaInspector
from app.services.fast_router import fast_route_question
from app.services.llm import get_default_llm
from app.services.pydantic_agents import plan_query_structured
from app.services.vector_store import get_vector_store

logger = logging.getLogger(__name__)


def query_planner_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    Analyze the user's question, route fast-path intents, and retrieve
    schema + governed KPI context via Qdrant.
    """
    question = state["user_question"]
    conversation_history = state.get("conversation_history", [])
    settings = get_settings()

    logger.info("Query planner processing: %s", question[:100])

    # Stage 1: Deterministic low-latency fast-path router
    if settings.ENABLE_FAST_ROUTER:
        fast = fast_route_question(question)
        if fast.route == "blocked_intent":
            logger.warning("Fast-path blocked destructive intent: %s", question[:100])
            return {
                "is_data_question": False,
                "routing_path": "fast_path_blocked",
                "planner_engine": "fast_router",
                "guardrail_blocked": True,
                "guardrail_result": {
                    "is_valid": False,
                    "reason": fast.reason,
                    "engine": "fast_intent_router",
                    "blocked_rule": "destructive_intent",
                    "checks_passed": [],
                },
                "final_answer": fast.suggested_response,
                "status": "blocked",
                "relevant_tables": [],
                "relevant_schema": "",
                "matched_metrics": [],
                "reference_examples": [],
                "semantic_context": "",
            }
        if fast.route == "out_of_scope":
            logger.info("Fast-path out-of-scope: %s", fast.reason)
            return {
                "is_data_question": False,
                "routing_path": "fast_path_oos",
                "planner_engine": "fast_router",
                "final_answer": fast.suggested_response,
                "status": "out_of_scope",
                "relevant_tables": [],
                "relevant_schema": "",
                "matched_metrics": [],
                "reference_examples": [],
                "semantic_context": "",
            }

    # Stage 2: Schema introspection + Qdrant vector retrieval
    session_id = state.get("session_id", "default")
    from app.database.session_db import get_session_db_manager

    db_mgr = get_session_db_manager()
    session_engine = db_mgr.get_engine(session_id)
    inspector = SchemaInspector(engine=session_engine)
    table_descriptions = inspector.get_table_descriptions()
    all_tables = list(table_descriptions.keys())

    vector_store = get_vector_store()
    retrieved = vector_store.retrieve_context(question, table_descriptions)
    retrieval_mode = retrieved.get("mode", "introspection")
    candidate_table_hits = retrieved.get("tables", [])
    matched_metrics = retrieved.get("metrics", [])
    reference_examples = retrieved.get("examples", [])
    semantic_context = vector_store.format_semantic_context(matched_metrics, reference_examples)

    # Prefer top-K tables from Qdrant when confident, otherwise show full table list
    table_names_for_prompt = [t["table_name"] for t in candidate_table_hits] or all_tables
    table_desc_text = "\n".join(
        f"- {name}: {table_descriptions[name]}"
        for name in table_names_for_prompt
        if name in table_descriptions
    )

    if matched_metrics:
        kpi_lines = ", ".join(m["name"] for m in matched_metrics)
        table_desc_text += f"\n\nMatched Governed KPIs: {kpi_lines}"

    # Build conversation context
    conversation_context = ""
    if conversation_history:
        recent = conversation_history[-6:]
        lines = [f"{msg.get('role', 'user')}: {msg.get('content', '')}" for msg in recent]
        conversation_context = "Recent conversation:\n" + "\n".join(lines)

    system_content = QUERY_PLANNER_SYSTEM.format(table_descriptions=table_desc_text)
    human_content = QUERY_PLANNER_HUMAN.format(
        question=question,
        conversation_context=conversation_context,
    )

    # Stage 3: PydanticAI structured planning (with LangChain fallback)
    planner_engine = "pydantic_ai"
    structured_plan = plan_query_structured(system_content, human_content)

    if structured_plan is not None:
        is_data_question = structured_plan.is_data_question
        relevant_tables = list(structured_plan.relevant_tables)
        reasoning = structured_plan.reasoning
    else:
        planner_engine = "langchain"
        try:
            llm = get_default_llm()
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

            result = json.loads(response_text)
            is_data_question = bool(result.get("is_data_question", True))
            relevant_tables = list(result.get("relevant_tables", []))
            reasoning = str(result.get("reasoning", ""))
        except (json.JSONDecodeError, Exception) as e:
            logger.error("Query planner failed: %s", e)
            is_data_question = True
            relevant_tables = table_names_for_prompt or all_tables
            reasoning = "Fallback to vector-retrieved candidate tables."

    logger.info(
        "Query planner (%s/%s): is_data=%s, tables=%s, metrics=%s, reason=%s",
        planner_engine,
        retrieval_mode,
        is_data_question,
        relevant_tables,
        [m["id"] for m in matched_metrics],
        reasoning[:120],
    )

    # Include any tables required by matched KPI definitions
    if is_data_question:
        valid_tables = [t for t in relevant_tables if t in all_tables]
        for m in matched_metrics:
            for t in m.get("tables", []):
                if t in all_tables and t not in valid_tables:
                    valid_tables.append(t)
        if not valid_tables:
            valid_tables = table_names_for_prompt or all_tables
        relevant_schema = inspector.get_tables_schema_text(valid_tables)
        relevant_tables = valid_tables
    else:
        relevant_schema = ""

    return {
        "is_data_question": is_data_question,
        "routing_path": "llm_planner",
        "planner_engine": planner_engine,
        "retrieval_mode": retrieval_mode,
        "relevant_tables": relevant_tables,
        "relevant_schema": relevant_schema,
        "matched_metrics": [
            {
                "id": m["id"],
                "name": m["name"],
                "description": m["description"],
                "sql_expression": m["sql_expression"],
                "default_filter": m.get("default_filter", ""),
                "score": m.get("score", 0.0),
            }
            for m in matched_metrics
        ],
        "reference_examples": [
            {"question": ex["question"], "sql": ex["sql"], "score": ex.get("score", 0.0)}
            for ex in reference_examples
        ],
        "semantic_context": semantic_context,
    }
