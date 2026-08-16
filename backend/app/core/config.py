import os
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    app_name: str = "AI Labs"
    app_profile: str = os.getenv("APP_PROFILE", "mock")  # mock | n8n
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./ai_labs.db")
    # For postgres: postgresql+psycopg2://user:pass@localhost:5432/ailabs
    # Will fallback to sqlite if not provided
    secret_key: str = os.getenv("SECRET_KEY", "dev-secret-key-change-in-prod-32chars!")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24

    # Lab session
    default_session_duration_minutes: int = int(os.getenv("LAB_DURATION_MINUTES", "40"))
    warning_before_minutes: int = int(os.getenv("LAB_WARNING_MINUTES", "5"))
    sweep_interval_seconds: int = int(os.getenv("SWEEP_INTERVAL_SECONDS", "30"))
    poll_interval_seconds: int = int(os.getenv("POLL_INTERVAL_SECONDS", "12"))
    adaptive_poll_enabled: bool = True

    # Hint engine
    hint_auto_level1_after_seconds: int = int(os.getenv("HINT_AUTO_AFTER_SECONDS", "180")) # 3 min
    hint_rate_limit_seconds: int = int(os.getenv("HINT_RATE_LIMIT_SECONDS", "30"))

    # AI Gateway caps
    ai_max_tokens_per_call: int = int(os.getenv("AI_MAX_TOKENS_PER_CALL", "2000"))
    ai_max_calls_per_session: int = int(os.getenv("AI_MAX_CALLS_PER_SESSION", "20"))
    ai_allowed_models: str = os.getenv("AI_ALLOWED_MODELS", "gpt-4o-mini,gpt-4o,gpt-3.5-turbo")
    ai_timeout_ms: int = int(os.getenv("AI_TIMEOUT_MS", "30000"))
    openai_api_key: Optional[str] = os.getenv("OPENAI_API_KEY")
    anthropic_api_key: Optional[str] = os.getenv("ANTHROPIC_API_KEY")

    # n8n
    n8n_base_url: Optional[str] = os.getenv("N8N_BASE_URL")
    n8n_api_key: Optional[str] = os.getenv("N8N_API_KEY")
    max_concurrent_sessions: int = int(os.getenv("MAX_CONCURRENT_SESSIONS", "200"))

    # CORS
    cors_origins: str = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000,http://localhost:8080")

    @property
    def allowed_models_list(self):
        return [m.strip() for m in self.ai_allowed_models.split(",") if m.strip()]

    @property
    def is_mock_profile(self):
        return self.app_profile == "mock"

    class Config:
        env_file = ".env"

settings = Settings()
