"""Application configuration for Guardião de Contratos PMOC — ClimaForte."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root is two levels up from backend/app/config.py
BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_DB_FILE = REPO_ROOT / "data" / "guardiao_pmoc.db"


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or optional .env file."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Guardião de Contratos PMOC — ClimaForte"
    APP_VERSION: str = "0.1.0"

    # Optional explicit SQLAlchemy URL (takes precedence if set, e.g. sqlite:///:memory: in tests)
    DATABASE_URL: str | None = None
    # Optional filesystem path for SQLite DB (used by Docker / OCI deployment)
    DB_PATH: str | None = None

    # Anthropic Claude API settings (leave blank for offline/mock demo mode)
    ANTHROPIC_API_KEY: str | None = None
    LLM_MODEL: str = "claude-sonnet-4-5"
    ZERO_DATA_RETENTION: bool = True

    # Financial / IPCA reference parameters
    IPCA_ANNUAL_RATE: float = 0.051  # 5.1% a.a.
    REFERENCE_DATE: str = "2027-01-01"

    # Web / CORS settings
    ALLOWED_ORIGINS: str = "*"
    PORT: int = 8000

    @property
    def USE_MOCK_LLM(self) -> bool:
        """Return True when ANTHROPIC_API_KEY is missing or blank."""
        return not bool(self.ANTHROPIC_API_KEY and self.ANTHROPIC_API_KEY.strip())

    @property
    def resolved_database_url(self) -> str:
        """Resolve SQLAlchemy database URL cleanly from DATABASE_URL, DB_PATH, or repo default."""
        if self.DATABASE_URL and self.DATABASE_URL.strip():
            url = self.DATABASE_URL.strip()
            if url.startswith("sqlite:///./"):
                rel = url.removeprefix("sqlite:///./")
                return f"sqlite:///{(REPO_ROOT / rel).resolve()}"
            return url

        if self.DB_PATH and self.DB_PATH.strip():
            db_path = Path(self.DB_PATH.strip())
            if not db_path.is_absolute():
                db_path = (REPO_ROOT / db_path).resolve()
            return f"sqlite:///{db_path}"

        return f"sqlite:///{DEFAULT_DB_FILE.resolve()}"

    @property
    def cors_origins(self) -> list[str]:
        """Parse comma-separated ALLOWED_ORIGINS into a list for FastAPI CORSMiddleware."""
        raw = (self.ALLOWED_ORIGINS or "*").strip()
        if raw == "*":
            return ["*"]
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    @property
    def reference_date(self) -> date:
        """Parse REFERENCE_DATE ISO string into a date object."""
        return date.fromisoformat(self.REFERENCE_DATE)


def get_settings() -> Settings:
    """Instantiate fresh Settings from current environment."""
    return Settings()


settings = get_settings()
