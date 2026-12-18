"""
Qdrant Vector Context Store for Schemas, Governed KPIs, and Few-Shot SQL Examples.

Features:
- Loads governed business metrics and verified SQL examples from `app/semantic/metrics.yaml`.
- Indexes table schemas + metric definitions + examples into Qdrant (remote server via
  `QDRANT_URL`, or automatic in-memory `QdrantClient(":memory:")` fallback for local dev/CI).
- Uses lightweight deterministic hashed word/bigram L2-normalized embeddings (no heavy
  ML downloads or API key required) blended with keyword/synonym boosting for high recall.
- Graceful degradation if `qdrant-client` is unavailable or Qdrant is unreachable.
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
from pathlib import Path
from typing import Any

import yaml

from app.config import get_settings

try:
    from qdrant_client import QdrantClient
    from qdrant_client.models import (
        Distance,
        FieldCondition,
        Filter,
        MatchValue,
        PointStruct,
        VectorParams,
    )

    HAS_QDRANT = True
except ImportError:  # pragma: no cover
    QdrantClient = None  # type: ignore[assignment]
    HAS_QDRANT = False

logger = logging.getLogger(__name__)

EMBED_DIM = 384
METRICS_PATH = Path(__file__).resolve().parents[1] / "semantic" / "metrics.yaml"

_STOPWORDS = {
    "the", "a", "an", "of", "for", "to", "in", "by", "on", "with", "at", "from",
    "is", "are", "was", "were", "be", "been", "what", "which", "who", "how",
    "many", "much", "show", "me", "give", "list", "get", "find", "all", "and", "or",
}


def load_semantic_layer(path: Path | None = None) -> dict[str, Any]:
    """Load governed KPI definitions and verified SQL examples from YAML."""
    target = path or METRICS_PATH
    if not target.exists():
        logger.warning("Semantic metrics file not found at %s", target)
        return {"version": "1.0", "domain": "unknown", "metrics": [], "examples": []}
    with open(target, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    data.setdefault("metrics", [])
    data.setdefault("examples", [])
    return data


def _tokenize(text: str) -> list[str]:
    raw = re.findall(r"[a-z0-9_]+", (text or "").lower())
    return [t for t in raw if len(t) > 1 and t not in _STOPWORDS]


def _embed_text(text: str, dim: int = EMBED_DIM) -> list[float]:
    """
    Deterministic signed feature-hashing embedding over unigrams, bigrams, and stems.

    Runs in sub-millisecond time with zero external API keys or model downloads,
    producing cosine-comparable L2-normalized vectors suitable for Qdrant storage.
    """
    tokens = _tokenize(text)
    if not tokens:
        return [0.0] * dim

    vec = [0.0] * dim
    features: list[tuple[str, float]] = []

    for tok in tokens:
        features.append((f"u:{tok}", 1.0))
        if len(tok) > 4:
            features.append((f"s:{tok[:4]}", 0.6))
        if len(tok) > 5 and tok.endswith("s"):
            features.append((f"u:{tok[:-1]}", 0.7))

    for i in range(len(tokens) - 1):
        features.append((f"b:{tokens[i]}_{tokens[i+1]}", 0.85))

    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest[:4], "little")
        idx = h % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def _keyword_overlap(query_tokens: set[str], doc_text: str) -> float:
    if not query_tokens:
        return 0.0
    doc_tokens = set(_tokenize(doc_text))
    if not doc_tokens:
        return 0.0
    matches = query_tokens.intersection(doc_tokens)
    # Also allow prefix matches (e.g. "cancel" <-> "cancelled")
    if len(matches) < len(query_tokens):
        for qt in query_tokens:
            if len(qt) >= 4 and qt not in matches:
                if any(dt.startswith(qt[:4]) for dt in doc_tokens):
                    matches.add(qt)
    return len(matches) / len(query_tokens)


class ContextVectorStore:
    """Qdrant-backed retrieval engine for tables, governed KPIs, and SQL examples."""

    def __init__(
        self,
        qdrant_url: str | None = None,
        in_memory: bool | None = None,
        collection_name: str | None = None,
    ):
        settings = get_settings()
        self.qdrant_url = qdrant_url if qdrant_url is not None else settings.QDRANT_URL
        self.api_key = settings.QDRANT_API_KEY
        self.collection_name = collection_name or settings.QDRANT_COLLECTION
        self._force_memory = bool(in_memory) if in_memory is not None else False
        self._client: Any = None
        self._mode: str = "uninitialized"
        self._semantic_data: dict[str, Any] = load_semantic_layer()
        self._indexed_tables_sig: str = ""
        self._fallback_docs: list[dict[str, Any]] = []

    @property
    def mode(self) -> str:
        self._ensure_client()
        return self._mode

    def _ensure_client(self) -> None:
        if self._mode != "uninitialized":
            return

        if not HAS_QDRANT or QdrantClient is None:
            self._mode = "lexical_fallback"
            self._seed_fallback_semantic_docs()
            return

        if not self._force_memory and self.qdrant_url:
            try:
                client = QdrantClient(
                    url=self.qdrant_url,
                    api_key=self.api_key,
                    timeout=2.0,
                    check_compatibility=False,
                )
                client.get_collections()
                self._client = client
                self._mode = "qdrant_remote"
                self._ensure_collection()
                self._index_semantic_docs()
                logger.info("Connected to remote Qdrant at %s (collection=%s)", self.qdrant_url, self.collection_name)
                return
            except Exception as e:
                logger.info("Remote Qdrant unreachable (%s); using in-memory Qdrant fallback", e)

        try:
            self._client = QdrantClient(":memory:")
            self._mode = "qdrant_memory"
            self._ensure_collection()
            self._index_semantic_docs()
            logger.info("Initialized in-memory Qdrant store (collection=%s)", self.collection_name)
        except Exception as e:
            logger.warning("In-memory Qdrant init failed (%s); using lexical fallback", e)
            self._client = None
            self._mode = "lexical_fallback"
            self._seed_fallback_semantic_docs()

    def _ensure_collection(self) -> None:
        assert self._client is not None
        existing = [c.name for c in self._client.get_collections().collections]
        if self.collection_name not in existing:
            self._client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=EMBED_DIM, distance=Distance.COSINE),
            )

    def _stable_id(self, key: str) -> int:
        return int(hashlib.blake2b(key.encode("utf-8"), digest_size=8).hexdigest(), 16) & ((1 << 62) - 1)

    def _build_semantic_docs(self) -> list[dict[str, Any]]:
        docs: list[dict[str, Any]] = []
        for metric in self._semantic_data.get("metrics", []):
            synonyms = " ".join(metric.get("synonyms", []))
            tables = " ".join(metric.get("tables", []))
            text = (
                f"{metric['name']} {metric['description']} "
                f"synonyms: {synonyms} tables: {tables}"
            )
            docs.append({
                "key": f"metric:{metric['id']}",
                "kind": "metric",
                "text": text,
                "payload": {
                    "kind": "metric",
                    "id": metric["id"],
                    "name": metric["name"],
                    "description": metric["description"],
                    "tables": metric.get("tables", []),
                    "sql_expression": metric["sql_expression"],
                    "default_filter": metric.get("default_filter", ""),
                    "synonyms": metric.get("synonyms", []),
                    "text": text,
                },
            })
        for idx, ex in enumerate(self._semantic_data.get("examples", [])):
            tables = " ".join(ex.get("tables", []))
            text = f"{ex['question']} tables: {tables}"
            docs.append({
                "key": f"example:{idx}",
                "kind": "example",
                "text": text,
                "payload": {
                    "kind": "example",
                    "id": f"ex_{idx}",
                    "question": ex["question"],
                    "tables": ex.get("tables", []),
                    "sql": ex["sql"].strip(),
                    "text": text,
                },
            })
        return docs

    def _seed_fallback_semantic_docs(self) -> None:
        self._fallback_docs = [
            d for d in self._fallback_docs if d["kind"] == "table"
        ] + self._build_semantic_docs()

    def _index_semantic_docs(self) -> None:
        if self._client is None:
            self._seed_fallback_semantic_docs()
            return
        docs = self._build_semantic_docs()
        if not docs:
            return
        points = [
            PointStruct(
                id=self._stable_id(d["key"]),
                vector=_embed_text(d["text"]),
                payload=d["payload"],
            )
            for d in docs
        ]
        self._client.upsert(collection_name=self.collection_name, points=points)

    def sync_tables(self, table_descriptions: dict[str, str]) -> None:
        """Index live database table descriptions into Qdrant (idempotent)."""
        self._ensure_client()
        sig = "|".join(f"{k}:{v}" for k, v in sorted(table_descriptions.items()))
        if sig == self._indexed_tables_sig:
            return

        docs = [
            {
                "key": f"table:{table_name}",
                "kind": "table",
                "text": f"{table_name} {desc}",
                "payload": {
                    "kind": "table",
                    "table_name": table_name,
                    "description": desc,
                    "text": f"{table_name} {desc}",
                },
            }
            for table_name, desc in table_descriptions.items()
        ]

        if self._client is not None and docs:
            try:
                points = [
                    PointStruct(
                        id=self._stable_id(d["key"]),
                        vector=_embed_text(d["text"]),
                        payload=d["payload"],
                    )
                    for d in docs
                ]
                self._client.upsert(collection_name=self.collection_name, points=points)
            except Exception as e:
                logger.warning("Failed to upsert table schemas to Qdrant: %s", e)

        self._fallback_docs = [d for d in self._fallback_docs if d["kind"] != "table"] + docs
        self._indexed_tables_sig = sig

    def _search_kind(self, query: str, kind: str, top_k: int) -> list[dict[str, Any]]:
        self._ensure_client()
        query_tokens = set(_tokenize(query))

        if self._client is not None:
            try:
                q_vec = _embed_text(query)
                flt = Filter(must=[FieldCondition(key="kind", match=MatchValue(value=kind))])
                if hasattr(self._client, "query_points"):
                    res = self._client.query_points(
                        collection_name=self.collection_name,
                        query=q_vec,
                        query_filter=flt,
                        limit=max(top_k * 3, 10),
                    )
                    hits = res.points
                else:
                    hits = self._client.search(
                        collection_name=self.collection_name,
                        query_vector=q_vec,
                        query_filter=flt,
                        limit=max(top_k * 3, 10),
                    )
                scored = []
                for h in hits:
                    payload = dict(h.payload or {})
                    kw_score = _keyword_overlap(query_tokens, payload.get("text", ""))
                    combined = 0.55 * float(h.score or 0.0) + 0.45 * kw_score
                    payload["score"] = round(combined, 4)
                    scored.append(payload)
                scored.sort(key=lambda x: x["score"], reverse=True)
                return scored[:top_k]
            except Exception as e:
                logger.warning("Qdrant query failed (%s); falling back to lexical scoring", e)

        # Lexical fallback
        scored = []
        for doc in self._fallback_docs:
            if doc["kind"] != kind:
                continue
            payload = dict(doc["payload"])
            payload["score"] = round(_keyword_overlap(query_tokens, doc["text"]), 4)
            scored.append(payload)
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def retrieve_context(
        self,
        question: str,
        available_tables: dict[str, str],
        top_k_tables: int | None = None,
        top_k_metrics: int | None = None,
        top_k_examples: int | None = None,
    ) -> dict[str, Any]:
        """
        Retrieve relevant tables, governed KPIs, and verified SQL examples for a question.
        """
        settings = get_settings()
        self.sync_tables(available_tables)

        kt = top_k_tables if top_k_tables is not None else settings.QDRANT_TOP_K_TABLES
        km = top_k_metrics if top_k_metrics is not None else settings.QDRANT_TOP_K_METRICS
        ke = top_k_examples if top_k_examples is not None else settings.QDRANT_TOP_K_EXAMPLES

        table_hits = [
            h for h in self._search_kind(question, "table", kt)
            if h.get("table_name") in available_tables
        ]
        # Only return KPIs & examples that match tables present in the active DB
        avail_set = set(available_tables.keys())
        metric_hits = [
            h for h in self._search_kind(question, "metric", km)
            if h.get("score", 0.0) >= 0.12
            and set(h.get("tables", [])).issubset(avail_set)
        ]
        example_hits = [
            h for h in self._search_kind(question, "example", ke)
            if h.get("score", 0.0) >= 0.15
            and set(h.get("tables", [])).issubset(avail_set)
        ]

        return {
            "mode": self.mode,
            "tables": table_hits,
            "metrics": metric_hits,
            "examples": example_hits,
        }

    def format_semantic_context(self, metrics: list[dict[str, Any]], examples: list[dict[str, Any]]) -> str:
        """Render retrieved KPI definitions and few-shot examples into compact prompt text."""
        parts: list[str] = []
        if metrics:
            lines = ["Governed Business Metrics (use these exact formulas when applicable):"]
            for m in metrics:
                filt = f" WHERE {m['default_filter']}" if m.get("default_filter") else ""
                lines.append(
                    f"  - {m['name']} ({m['id']}): {m['sql_expression']}{filt} — {m['description']}"
                )
            parts.append("\n".join(lines))
        if examples:
            lines = ["Verified Reference SQL Patterns:"]
            for ex in examples:
                lines.append(f"  Q: {ex['question']}\n  SQL: {ex['sql']}")
            parts.append("\n".join(lines))
        return "\n\n".join(parts)

    def get_status(self) -> dict[str, Any]:
        """Return vector store health/index status for API & UI."""
        self._ensure_client()
        point_count = 0
        if self._client is not None:
            try:
                info = self._client.get_collection(self.collection_name)
                point_count = int(getattr(info, "points_count", 0) or 0)
            except Exception:
                point_count = 0
        return {
            "mode": self._mode,
            "collection": self.collection_name,
            "points_count": point_count,
            "metrics_count": len(self._semantic_data.get("metrics", [])),
            "examples_count": len(self._semantic_data.get("examples", [])),
            "qdrant_url": self.qdrant_url if self._mode == "qdrant_remote" else "in-memory",
        }


_vector_store: ContextVectorStore | None = None


def get_vector_store() -> ContextVectorStore:
    """Return singleton ContextVectorStore instance."""
    global _vector_store
    if _vector_store is None:
        settings = get_settings()
        _vector_store = ContextVectorStore(in_memory=not settings.QDRANT_ENABLED)
    return _vector_store
