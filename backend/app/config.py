"""
Application configuration using Pydantic BaseSettings.

All configuration is loaded from environment variables or .env file.
No secrets are hard-coded.
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # --- LLM Configuration ---
    LLM_PROVIDER: Literal["openai", "google_genai", "anthropic", "groq"] = "openai"
    LLM_MODEL: str = "gpt-4o"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str | None = None
    LLM_TEMPERATURE: float = 0.0
    USE_PYDANTIC_AI: bool = True

    # --- Database Configuration ---
    DATABASE_URL: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/agenticsql"
    DATABASE_URL_READONLY: str = "postgresql+psycopg2://readonly_user:readonly_pass@localhost:5432/agenticsql"
    AUDIT_DB_URL: str = ""  # Optional override; defaults to DATABASE_URL (falls back to SQLite)

    # --- Vector Store (Qdrant) Configuration ---
    QDRANT_ENABLED: bool = True
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: str | None = None
    QDRANT_COLLECTION: str = "agenticsql_context"
    QDRANT_TOP_K_TABLES: int = 4
    QDRANT_TOP_K_METRICS: int = 3
    QDRANT_TOP_K_EXAMPLES: int = 2

    # --- Application Settings ---
    MAX_RETRY_COUNT: int = 3
    MAX_RESULT_ROWS: int = 1000
    QUERY_TIMEOUT_SECONDS: int = 30
    LOG_LEVEL: str = "INFO"
    ENABLE_FAST_ROUTER: bool = True

    # --- FastAPI ---
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:8501"

    # --- Frontend ---
    FRONTEND_PORT: int = 3000
    BACKEND_URL: str = "http://localhost:8000"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
        "extra": "ignore",
    }


@lru_cache()
def get_settings() -> Settings:
    """Get cached application settings instance."""
    return Settings()
