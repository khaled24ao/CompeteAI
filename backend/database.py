"""Database service and session management."""
import logging
from typing import Optional, Generator
from contextlib import contextmanager
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy.ext.declarative import declarative_base
import redis
from redis import Redis

from config import config_by_name

logger = logging.getLogger(__name__)

# SQLAlchemy base (models imported separately)
Base = None  # Will be set after models import

# Global engine and session factory
_engine = None
_SessionFactory = None
_redis_client: Optional[Redis] = None


def init_db(app=None, config_name: str = None):
    """Initialize database connections.

    Args:
        app: Flask app instance (optional)
        config_name: Configuration name (development/production)
    """
    global _engine, _SessionFactory, _redis_client, Base

    # Skip if already initialized
    if _engine is not None:
        logger.debug("Database already initialized, skipping")
        return

    # Get config
    if config_name is None and app:
        config_name = app.config.get("FLASK_ENV", "development")
    elif config_name is None:
        config_name = "development"

    config_class = config_by_name.get(config_name, config_by_name["default"])

    # ---- Database ----
    db_url = config_class.SQLALCHEMY_DATABASE_URI
    if not db_url:
        raise ValueError("SQLALCHEMY_DATABASE_URI not configured")

    logger.info(f"Initializing database: {db_url.split('@')[-1]}")  # Log only host/db, not credentials

    # Engine settings - adjust for SQLite vs PostgreSQL
    engine_kwargs = {
        "echo": config_class.DEBUG,
    }
    
    # PostgreSQL-specific settings
    if "postgresql" in db_url:
        engine_kwargs.update({
            "pool_size": 20,
            "max_overflow": 30,
            "pool_pre_ping": True,
            "pool_recycle": 3600,
        })
    else:
        # SQLite - use StaticPool for in-memory or NullPool for file-based
        from sqlalchemy.pool import StaticPool
        if "mode=memory" in db_url or ":memory:" in db_url:
            engine_kwargs["poolclass"] = StaticPool
        else:
            # For file-based SQLite, don't use a pool (connections are file-level)
            pass  # Default QueuePool works fine for SQLite files

    _engine = create_engine(db_url, **engine_kwargs)

    # Import models (must be after engine creation)
    from backend.models import Base as ModelsBase
    global Base
    Base = ModelsBase

    # Create all tables (in production use Alembic migrations)
    if config_name == "development":
        Base.metadata.create_all(_engine)
        logger.info("Created database tables (development mode)")
    elif config_name == "production":
        try:
            from alembic.config import Config
            from alembic import command
            alembic_cfg = Config("alembic.ini")
            command.upgrade(alembic_cfg, "head")
        except Exception as e:
            logger.warning(f"Alembic not configured, skipping migrations: {e}")

    # Session factory
    _SessionFactory = scoped_session(sessionmaker(
        bind=_engine,
        autocommit=False,
        autoflush=False,
    ))

    # ---- Redis ----
    redis_url = config_class.REDIS_URL
    if redis_url:
        _redis_client = redis.from_url(redis_url, decode_responses=True)
        try:
            _redis_client.ping()
            logger.info("Connected to Redis successfully")
        except Exception as e:
            logger.warning(f"Redis connection failed: {e}")
            _redis_client = None
    else:
        logger.warning("REDIS_URL not configured, caching disabled")
        _redis_client = None

    if app:
        app.db_engine = _engine
        app.db_session_factory = _SessionFactory
        app.redis_client = _redis_client


def get_engine():
    """Get SQLAlchemy engine."""
    if _engine is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    return _engine


def get_session():
    """Get a database session (thread-local)."""
    if _SessionFactory is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    return _SessionFactory()


def get_redis() -> Optional[Redis]:
    """Get Redis client."""
    return _redis_client


@contextmanager
def session_scope() -> Generator:
    """Provide a transactional scope around a series of operations."""
    session = get_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def close_db():
    """Close database connections (for cleanup)."""
    global _engine, _SessionFactory, _redis_client
    if _SessionFactory:
        _SessionFactory.remove()
    if _engine:
        _engine.dispose()
    if _redis_client:
        _redis_client.close()
    logger.info("Database connections closed")
