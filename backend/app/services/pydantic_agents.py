"""
PydanticAI Typed Structured Agent Layer.

Uses PydanticAI Agents for strict Pydantic-validated structured outputs on
high-leverage reasoning nodes (Query Planning and Error Diagnosis), keeping
LangGraph as the outer stateful orchestrator.

Falls back cleanly when PydanticAI or the provider SDK is unavailable or when
unit tests mock LangChain directly.
"""

from __future__ import annotations

import logging
from typing import Literal

from pydantic import BaseModel, Field

from app.config import get_settings

try:
    from pydantic_ai import Agent as PydanticAIAgent

    HAS_PYDANTIC_AI = True
except ImportError:  # pragma: no cover
    PydanticAIAgent = None  # type: ignore[assignment]
    HAS_PYDANTIC_AI = False

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Strict Typed Output Contracts
# ---------------------------------------------------------------------------

class QueryPlanOutput(BaseModel):
    """Structured output contract for the Query Planner node."""

    is_data_question: bool = Field(
        description="True if the question can be answered from the connected database tables."
    )
    relevant_tables: list[str] = Field(
        default_factory=list,
        description="Exact table names required to answer the question.",
    )
    intent_category: Literal[
        "aggregation",
        "ranking",
        "trend",
        "comparison",
        "lookup",
        "cohort",
        "out_of_scope",
    ] = Field(
        default="aggregation",
        description="Analytical intent classification.",
    )
    confidence: float = Field(
        default=0.85,
        ge=0.0,
        le=1.0,
        description="Planner confidence in table selection and intent.",
    )
    reasoning: str = Field(
        default="",
        description="Concise rationale for table selection and scope decision.",
    )


class ErrorDiagnosisOutput(BaseModel):
    """Structured output contract for the Error Analyzer node."""

    error_type: Literal[
        "syntax_error",
        "missing_column",
        "missing_table",
        "type_mismatch",
        "aggregation_error",
        "ambiguous_column",
        "join_error",
        "dialect_error",
        "timeout",
        "unknown",
    ] = Field(default="unknown", description="Normalized SQL failure taxonomy.")
    root_cause: str = Field(description="Precise technical root cause of the SQL error.")
    fix_suggestion: str = Field(description="Actionable rewrite instruction for the SQL corrector.")
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


def _resolve_model_string() -> str | None:
    """Map configured provider/model to PydanticAI's provider:model format."""
    settings = get_settings()
    if not settings.LLM_API_KEY:
        return None
    provider_map = {
        "openai": "openai",
        "google_genai": "google-gla",
        "anthropic": "anthropic",
        "groq": "groq",
    }
    prefix = provider_map.get(settings.LLM_PROVIDER)
    if not prefix:
        return None
    return f"{prefix}:{settings.LLM_MODEL}"


def plan_query_structured(
    system_prompt: str,
    user_prompt: str,
) -> QueryPlanOutput | None:
    """
    Run Query Planner using PydanticAI for strict schema-validated output.
    Returns None if disabled, unavailable, or provider execution fails so the
    caller can fall back gracefully to the configured LangChain model.
    """
    settings = get_settings()
    if not settings.USE_PYDANTIC_AI or not HAS_PYDANTIC_AI or PydanticAIAgent is None:
        return None

    model_str = _resolve_model_string()
    if not model_str:
        return None

    try:
        agent = PydanticAIAgent(
            model_str,
            output_type=QueryPlanOutput,
            system_prompt=system_prompt,
        )
        result = agent.run_sync(user_prompt)
        return result.output
    except Exception as e:
        logger.debug("PydanticAI query planner unavailable/failed (%s); falling back to LangChain", e)
        return None


def diagnose_error_structured(
    system_prompt: str,
    user_prompt: str,
) -> ErrorDiagnosisOutput | None:
    """
    Run SQL Error Diagnosis using PydanticAI for strict schema-validated output.
    Returns None on fallback so LangChain error analyzer continues seamlessly.
    """
    settings = get_settings()
    if not settings.USE_PYDANTIC_AI or not HAS_PYDANTIC_AI or PydanticAIAgent is None:
        return None

    model_str = _resolve_model_string()
    if not model_str:
        return None

    try:
        agent = PydanticAIAgent(
            model_str,
            output_type=ErrorDiagnosisOutput,
            system_prompt=system_prompt,
        )
        result = agent.run_sync(user_prompt)
        return result.output
    except Exception as e:
        logger.debug("PydanticAI error analyzer unavailable/failed (%s); falling back to LangChain", e)
        return None
