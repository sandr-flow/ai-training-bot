"""Application settings loaded from environment variables."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

# Force load .env at module initialization
load_dotenv(override=True)


class Settings(BaseSettings):
    """Application configuration settings loaded from environment variables."""
    
    # Required for startup
    BOT_TOKEN: str = Field(..., description="Telegram bot token")

    # Backend (used in services)
    BACKEND_BASE_URL: str | None = Field(default=None, description="Backend base URL")
    BACKEND_TIMEOUT: float = Field(default=10.0, description="Backend request timeout (sec)")
    BACKEND_MAX_RETRIES: int = Field(default=3, description="Max retries for backend requests")

    # Database
    DATABASE_URL: str | None = Field(default=None, description="postgresql+asyncpg://...")
    DATABASE_SSL_MODE: str = Field(default="prefer", description="PostgreSQL SSL mode (disable/prefer/require)")

    # Authentication (role passwords)
    AUTH_PASSWORD_USER: str | None = Field(default=None, description="Password for user role")
    AUTH_PASSWORD_ADMIN: str | None = Field(default=None, description="Password for admin role")

    # Metrics and observability
    METRICS_PORT: int = Field(default=8000, description="Prometheus metrics HTTP server port")
    SENTRY_DSN: str | None = Field(default=None, description="Sentry DSN (optional)")
    SENTRY_ENV: str = Field(default="dev", description="Sentry environment")

    # Scheduler
    APSCHEDULER_TIMEZONE: str = Field(default="UTC", description="Scheduler timezone")
    
    # Google Sheets export (background)
    SHEETS_EXPORT_ENABLED: bool = Field(default=False, description="Enable background export to Google Sheets")
    
    # Webhook settings
    WEBHOOK_ENABLED: bool = Field(default=False, description="Use webhook instead of polling")
    WEBHOOK_HOST: str | None = Field(default=None, description="Webhook host (e.g., https://your-app.amvera.ru)")
    WEBHOOK_PATH: str = Field(default="/webhook", description="Webhook path")
    WEBHOOK_PORT: int = Field(default=80, description="aiohttp server port")
    
    # OpenAI API
    OPENAI_API_KEY: str | None = Field(default=None, description="OpenAI API key")
    
    # Google Gemini API
    GEMINI_API_KEY: str | None = Field(default=None, description="Google Gemini API key")
    
    # Input validation
    # Text messages
    TEXT_MAX_LENGTH: int = Field(default=12000, description="Max text message length (chars)")
    TEXT_MAX_LINES: int = Field(default=50, description="Max lines in message")
    TEXT_MIN_LENGTH: int = Field(default=1, description="Min text message length (chars)")
    
    # Voice messages
    VOICE_MAX_SIZE_MB: float = Field(default=25.0, description="Max voice file size (MB)")
    VOICE_MAX_DURATION_SEC: int = Field(default=300, description="Max voice message duration (sec)")
    VOICE_MIN_DURATION_SEC: float = Field(default=0.5, description="Min voice message duration (sec)")
    
    # Rate limiting
    MAX_REQUESTS_PER_MINUTE: int = Field(default=20, description="Max AI requests per user per minute")
    MAX_REQUESTS_PER_HOUR: int = Field(default=100, description="Max AI requests per user per hour")

    # AI provider timeouts and retries
    AI_REQUEST_TIMEOUT_SEC: float = Field(default=30.0, description="AI provider request timeout (sec)")
    AI_REQUEST_MAX_RETRIES: int = Field(default=3, description="Max AI provider request retries")
    AI_REQUEST_RETRY_BACKOFF_SEC: float = Field(default=1.5, description="Retry backoff (sec)")

    # Transcription timeouts and retries
    TRANSCRIBE_TIMEOUT_SEC: float = Field(default=25.0, description="Transcription timeout (sec)")
    TRANSCRIBE_MAX_RETRIES: int = Field(default=2, description="Max transcription retries")
    TRANSCRIBE_RETRY_BACKOFF_SEC: float = Field(default=1.0, description="Transcription retry backoff (sec)")

    # Load from .env by default
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra='ignore')
