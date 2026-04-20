"""Configuration settings for CompeteAI application."""
import os
from dataclasses import dataclass, field
from typing import Optional, List


@dataclass
class Config:
    """Base configuration class."""
    # Flask
    DEBUG: bool = False
    TESTING: bool = False
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")

    # Database
    SQLALCHEMY_DATABASE_URI: str = os.getenv(
        "DATABASE_URL",
        "postgresql://localhost/competeai"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False

    # Redis
    REDIS_URL: Optional[str] = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # Celery
    CELERY_BROKER_URL: str = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
    CELERY_RESULT_BACKEND: str = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")

    # AI Providers
    GROQ_API_KEY: Optional[str] = os.getenv("GROQ_API_KEY")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama3-8b-8192")
    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY")
    ANTHROPIC_API_KEY: Optional[str] = os.getenv("ANTHROPIC_API_KEY")

    # External APIs
    NEWSAPI_KEY: Optional[str] = os.getenv("NEWSAPI_KEY")
    REDDIT_CLIENT_ID: Optional[str] = os.getenv("REDDIT_CLIENT_ID")
    REDDIT_CLIENT_SECRET: Optional[str] = os.getenv("REDDIT_CLIENT_SECRET")
    SENDGRID_API_KEY: Optional[str] = os.getenv("SENDGRID_API_KEY")
    STRIPE_SECRET_KEY: Optional[str] = os.getenv("STRIPE_SECRET_KEY")
    STRIPE_WEBHOOK_SECRET: Optional[str] = os.getenv("STRIPE_WEBHOOK_SECRET")

    # Server
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", 5000))

    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_FORMAT: str = os.getenv(
        "LOG_FORMAT",
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # Sentry
    SENTRY_DSN: Optional[str] = os.getenv("SENTRY_DSN")

    # CORS
    CORS_ALLOWED_ORIGINS: List[str] = field(
        default_factory=lambda: os.getenv("CORS_ALLOWED_ORIGINS", "*").split(",")
    )

    # Rate Limiting
    RATELIMIT_STORAGE_URL: str = os.getenv("RATELIMIT_STORAGE_URL", "redis://localhost:6379/0")
    RATELIMIT_DEFAULT: str = os.getenv("RATELIMIT_DEFAULT", "100/hour")

    # Feature Flags
    FEATURE_ASYNC_TASKS: bool = os.getenv("FEATURE_ASYNC_TASKS", "true").lower() == "true"
    FEATURE_WEBSOCKETS: bool = os.getenv("FEATURE_WEBSOCKETS", "true").lower() == "true"
    FEATURE_MULTI_MODEL: bool = os.getenv("FEATURE_MULTI_MODEL", "true").lower() == "true"
    FEATURE_EXPORT_PDF: bool = os.getenv("FEATURE_EXPORT_PDF", "true").lower() == "true"
    API_DOCUMENTATION: bool = os.getenv("API_DOCUMENTATION", "true").lower() == "true"
    ENABLE_METRICS: bool = os.getenv("ENABLE_METRICS", "true").lower() == "true"
    PREFER_COST_SAVING: bool = os.getenv("PREFER_COST_SAVING", "true").lower() == "true"


@dataclass
class DevelopmentConfig(Config):
    """Development configuration."""
    DEBUG: bool = True
    SEND_FILE_MAX_AGE_DEFAULT: int = 0  # Disable caching


@dataclass
class ProductionConfig(Config):
    """Production configuration."""
    DEBUG: bool = False
    RATELIMIT_DEFAULT: str = "50/hour"


@dataclass
class TestingConfig(Config):
    """Testing configuration."""
    TESTING: bool = True
    DEBUG: bool = True
    # Use SQLite for tests
    SQLALCHEMY_DATABASE_URI: str = "sqlite:///:memory:"
    CELERY_BROKER_URL: str = "memory://"
    CELERY_RESULT_BACKEND: str = "cache+memory://"


# Configuration dictionary
config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig,
}
