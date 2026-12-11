#H: load application settings and environment variables
"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ─── App ───
    APP_NAME: str = "EcoCert AI"
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    SECRET_KEY: str = ""

    # ─── Database ───
    DATABASE_URL: str = "postgresql+psycopg2://ecocert:ecocert_dev_password@localhost:5432/ecocert"

    # ─── Redis ───
    REDIS_URL: str = "redis://localhost:6379/0"
    # true: the analysis (Agents 2-5) is queued in Redis and run by the Celery
    # worker (app/workers). false: it runs inside the HTTP request.
    USE_WORKER: bool = False

    # ─── JWT ───
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24h

    # ─── AI / Agents ───
    AI_ENABLED: bool = False  # Set to true when Ollama or an LLM API is configured
    LLM_PROVIDER: str = "ollama"  # "ollama" or "openai_compatible"
    LLM_API_KEY: str = ""
    LLM_API_BASE_URL: str = "https://api.groq.com/openai/v1"
    LLM_MODEL: str = ""  # Overrides OLLAMA_MODEL when set
    LLM_TIMEOUT_SECONDS: float = 120.0
    OLLAMA_HOST: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "mistral:7b"

    @property
    def active_llm_model(self) -> str:
        return self.LLM_MODEL.strip() or self.OLLAMA_MODEL

    # ─── File Upload ───
    UPLOAD_DIR: str = "./storage"
    MAX_FILE_SIZE_MB: int = 10
    ALLOWED_EXTENSIONS: str = "pdf,csv"

    # ─── Email (Optional - Mailtrap for dev) ───
    SMTP_HOST: str = "smtp.mailtrap.io"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    FROM_EMAIL: str = ""

    # Address of the web frontend, used to build links sent by email (password reset)
    FRONTEND_URL: str = "http://localhost:8080"

    # ─── CORS ───
    CORS_ORIGINS: str = "http://localhost:8080,http://localhost:3000"

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)


settings = Settings()