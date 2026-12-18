"""
Governed Semantic KPI Layer API endpoint.

GET /api/metrics — Return governed business metrics, SQL expressions, and Qdrant index status.
"""

from fastapi import APIRouter

from app.services.vector_store import get_vector_store, load_semantic_layer

router = APIRouter(prefix="/api", tags=["semantic-layer"])


@router.get("/metrics")
async def get_metrics() -> dict:
    """Return governed KPI definitions and Qdrant vector store status."""
    semantic = load_semantic_layer()
    vector_status = get_vector_store().get_status()
    return {
        "version": semantic.get("version", "1.0"),
        "domain": semantic.get("domain", "ecommerce_analytics"),
        "metrics": semantic.get("metrics", []),
        "examples_count": len(semantic.get("examples", [])),
        "vector_store": vector_status,
    }
