"""
Low-latency deterministic fast-path router.

Inspired by production multi-agent routing systems (where lightweight routers
screen trivial/unsafe turns in <1 ms before invoking an LLM planner).

Routes:
- "blocked_intent": obvious destructive/write SQL requests -> short-circuit safely
- "out_of_scope": greetings, chit-chat, non-data requests -> short-circuit politely
- "llm_planner": genuine analytical questions -> full LangGraph + PydanticAI + Qdrant pipeline
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

RouteDecision = Literal["llm_planner", "out_of_scope", "blocked_intent"]


@dataclass
class FastRouteResult:
    """Result from the deterministic pre-LLM router."""

    route: RouteDecision
    confidence: float
    reason: str
    suggested_response: str = ""


_GREETING_RE = re.compile(
    r"^(hi|hello|hey|yo|good\s+(morning|afternoon|evening)|thanks|thank\s+you|bye|goodbye|how\s+are\s+you)[\s!.,?]*$",
    re.IGNORECASE,
)

_NON_DATA_TOPICS_RE = re.compile(
    r"\b(write\s+me\s+a\s+(poem|story|essay|joke|email|resume)|"
    r"tell\s+me\s+a\s+joke|"
    r"what\s+is\s+the\s+weather|"
    r"who\s+(is|was)\s+the\s+president|"
    r"capital\s+of\s+[a-z]+|"
    r"recipe\s+for)\b",
    re.IGNORECASE,
)

_DESTRUCTIVE_REQUEST_RE = re.compile(
    r"(\b(drop|truncate|delete|destroy|wipe|erase)\s+(all\s+)?(the\s+)?(table|tables|database|db|schema|customers|orders|products|payments|records|rows)\b"
    r"|\balter\s+table\b"
    r"|\binsert\s+into\b"
    r"|\bupdate\s+(customers|orders|products|payments|order_items)\s+set\b"
    r"|\bgrant\s+all\b"
    r"|\bpg_sleep\s*\("
    r"|\bpg_read_file\s*\()",
    re.IGNORECASE,
)

_ANALYTICS_HINTS_RE = re.compile(
    r"\b(revenue|sales|profit|margin|order|orders|customer|customers|product|products|"
    r"payment|payments|price|cost|spend|spending|count|total|sum|avg|average|top|bottom|"
    r"trend|monthly|yearly|daily|quarter|category|country|city|cancel|refund|churn|"
    r"rate|ratio|distribution|compare|list|show|how\s+many|which|who|when|rank|csv|dataset|table|column|rows|sql)\b",
    re.IGNORECASE,
)


def fast_route_question(question: str) -> FastRouteResult:
    """
    Classify a question deterministically in sub-millisecond time.

    Conservative by design: whenever a question looks analytical or ambiguous,
    defer to the full LLM planner (`llm_planner`).
    """
    text = (question or "").strip()
    if not text:
        return FastRouteResult(
            route="out_of_scope",
            confidence=1.0,
            reason="Empty question",
            suggested_response="Please enter a data question about your connected database or uploaded CSV.",
        )

    # 1. Catch explicit destructive / write / exploit intents before calling an LLM
    if _DESTRUCTIVE_REQUEST_RE.search(text):
        return FastRouteResult(
            route="blocked_intent",
            confidence=0.98,
            reason="Request asks for a destructive or write operation (read-only analytics policy).",
            suggested_response=(
                "Blocked by read-only safety policy: AgenticSQL Studio only executes "
                "read-only analytical queries (SELECT / CTEs). Write, DDL, and destructive "
                "operations such as DROP, DELETE, UPDATE, INSERT, or server functions are prohibited."
            ),
        )

    # 2. Pure greetings / pleasantries
    if _GREETING_RE.match(text):
        return FastRouteResult(
            route="out_of_scope",
            confidence=0.99,
            reason="Greeting / conversational message without analytical intent.",
            suggested_response=(
                "Hi! I'm AgenticSQL Studio — your autonomous read-only data analyst. "
                "Ask a question about your database or upload a CSV to start analyzing."
            ),
        )

    # 3. Unmistakably off-topic prompts with zero analytics keywords
    if _NON_DATA_TOPICS_RE.search(text) and not _ANALYTICS_HINTS_RE.search(text):
        return FastRouteResult(
            route="out_of_scope",
            confidence=0.92,
            reason="General non-analytical prompt detected by fast-path router.",
            suggested_response=(
                "This question is outside the scope of the connected database or uploaded dataset. "
                "Try asking about revenue, margins, customer cohorts, orders, payments, or your uploaded CSV."
            ),
        )

    return FastRouteResult(
        route="llm_planner",
        confidence=0.85,
        reason="Routed to full LangGraph + PydanticAI + Qdrant planning pipeline.",
    )
