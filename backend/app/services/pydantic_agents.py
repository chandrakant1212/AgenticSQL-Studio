"""
PydanticAI Typed Structured Agent Layer.

Uses PydanticAI Agents for strict Pydantic-validated structured outputs on
high-leverage reasoning nodes (Query Planning and Error Diagnosis), keeping
LangGraph as the outer stateful orchestrator.

Falls back cleanly when PydanticAI or the provider SDK is unavailable or when
unit tests mock LangChain directly.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging
from typing import Any, Literal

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


def _resolve_model() -> Any | None:
    """
    Build a PydanticAI Model instance using settings.LLM_API_KEY directly so
    providers work even when provider-specific env vars (e.g. GROQ_API_KEY)
    are not duplicated alongside LLM_API_KEY.
    """
    settings = get_settings()
    if not settings.LLM_API_KEY:
        return None

    provider = settings.LLM_PROVIDER
    model_name = settings.LLM_MODEL
    api_key = settings.LLM_API_KEY

    try:
        if provider == "groq":
            from pydantic_ai.models.groq import GroqModel
            from pydantic_ai.providers.groq import GroqProvider

            return GroqModel(model_name, provider=GroqProvider(api_key=api_key))
        if provider == "openai":
            from pydantic_ai.models.openai import OpenAIChatModel
            from pydantic_ai.providers.openai import OpenAIProvider

            kwargs: dict[str, object] = {"api_key": api_key}
            if settings.LLM_BASE_URL:
                kwargs["base_url"] = settings.LLM_BASE_URL
            return OpenAIChatModel(model_name, provider=OpenAIProvider(**kwargs))
        if provider == "anthropic":
            from pydantic_ai.models.anthropic import AnthropicModel
            from pydantic_ai.providers.anthropic import AnthropicProvider

            return AnthropicModel(model_name, provider=AnthropicProvider(api_key=api_key))
        if provider == "google_genai":
            from pydantic_ai.models.google import GoogleModel
            from pydantic_ai.providers.google import GoogleProvider

            return GoogleModel(model_name, provider=GoogleProvider(api_key=api_key))
    except Exception as e:
        logger.debug("Falling back to string model spec for %s: %s", provider, e)

    provider_map = {
        "openai": "openai",
        "google_genai": "google-gla",
        "anthropic": "anthropic",
        "groq": "groq",
    }
    prefix = provider_map.get(provider)
    return f"{prefix}:{model_name}" if prefix else None


def _run_agent_sync(agent: Any, user_prompt: str) -> Any:
    """Run a PydanticAI agent safely even inside an active asyncio event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return agent.run_sync(user_prompt)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(agent.run_sync, user_prompt).result()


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

    model = _resolve_model()
    if not model:
        return None

    try:
        agent = PydanticAIAgent(
            model,
            output_type=QueryPlanOutput,
            system_prompt=system_prompt,
        )
        result = _run_agent_sync(agent, user_prompt)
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

    model = _resolve_model()
    if not model:
        return None

    try:
        agent = PydanticAIAgent(
            model,
            output_type=ErrorDiagnosisOutput,
            system_prompt=system_prompt,
        )
        result = _run_agent_sync(agent, user_prompt)
        return result.output
    except Exception as e:
        logger.debug("PydanticAI error analyzer unavailable/failed (%s); falling back to LangChain", e)
        return None
