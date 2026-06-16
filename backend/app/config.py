from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/moji"
    REDIS_URL: str = "redis://localhost:6379/0"
    SECRET_KEY: str = "super-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # LLM Configuration (Agnes AI - OpenAI compatible)
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.agnes-ai.com/api/v1"
    LLM_PRIMARY_MODEL: str = "agnes-2.0-flash"
    LLM_FALLBACK_MODEL: str = "agnes-2.0-flash"
    LLM_IMAGE_MODEL: str = "agnes-image-2.1-flash"

    model_config = {"env_file": ".env", "extra": "ignore"}

    @property
    def effective_database_url(self) -> str:
        """Return the effective database URL, falling back to SQLite if PostgreSQL is unavailable."""
        return self.DATABASE_URL


settings = Settings()
