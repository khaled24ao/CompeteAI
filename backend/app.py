"""Flask application factory for CompeteAI - Enterprise Edition."""
import logging
from logging.handlers import RotatingFileHandler
import os
from datetime import datetime, timezone
from flask import Flask, request, g
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.exceptions import HTTPException

from config import config_by_name

# Global extensions
from backend.database import init_db
from backend.cache import init_redis
from backend.websocket import init_socketio, socketio
from backend.auth import jwt, init_jwt

logger = logging.getLogger(__name__)


def create_app(config_name: str = None) -> Flask:
    """Application factory pattern.

    Args:
        config_name: Configuration environment name (development, production, testing)

    Returns:
        Configured Flask application instance
    """
    # Determine configuration
    if config_name is None:
        config_name = os.getenv("FLASK_ENV", "development")

    config_class = config_by_name.get(config_name, config_by_name["default"])

    # Create Flask app
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )

    # Load configuration
    app.config.from_object(config_class)

    # === Setup Extensions ===

    # 1. Database (must be first)
    init_db(app, config_name)

    # 2. CORS
    CORS(app, origins=app.config.get("CORS_ALLOWED_ORIGINS", "*"))

    # 3. Rate Limiting
    storage_uri = app.config.get("RATELIMIT_STORAGE_URL")
    if storage_uri:
        limiter = Limiter(
            app=app,
            key_func=get_remote_address,
            default_limits=[app.config.get("RATELIMIT_DEFAULT", "100/hour")],
            storage_uri=storage_uri,
        )
    else:
        # Skip rate limiting when Redis is not available
        limiter = None
        app.extensions['limiter'] = limiter

    # 4. JWT Authentication
    init_jwt(app)

    # 5. Redis Caching
    init_redis(app)

    # 6. WebSocket
    if app.config.get("FEATURE_WEBSOCKETS", True):
        init_socketio(app)

    # 7. Swagger API Documentation
    if app.config.get("API_DOCUMENTATION", True):
        from backend.swagger import swagger, register_swagger, api_docs_bp
        register_swagger(app)
        app.register_blueprint(api_docs_bp, url_prefix="/docs")
    
    # 8. Sentry Error Tracking
    if app.config.get("SENTRY_DSN"):
        import sentry_sdk
        from sentry_sdk.integrations.flask import FlaskIntegration
        sentry_sdk.init(
            dsn=app.config["SENTRY_DSN"],
            integrations=[FlaskIntegration()],
            traces_sample_rate=0.1 if config_name == "production" else 1.0,
            environment=config_name,
        )
        logger.info("Sentry initialized")

    # === Setup Logging ===
    _setup_logging(app)

    # === Register Blueprints ===
    _register_blueprints(app)

    # === Register Error Handlers ===
    _register_error_handlers(app)

    # === Request Hooks ===
    @app.before_request
    def before_request():
        """Set up request context."""
        g.start_time = None
        g.request_id = os.urandom(8).hex()  # Short request ID

    @app.after_request
    def after_request(response):
        """Log request completion."""
        from backend.utils.logger import log_request
        if hasattr(g, 'start_time') and g.start_time:
            current = datetime.now(timezone.utc)
            duration = (current - g.start_time).total_seconds() * 1000
            log_request(
                logger=logger,
                method=request.method,
                path=request.path,
                status_code=response.status_code,
                duration_ms=duration,
                user_agent=request.headers.get('User-Agent'),
                ip_address=request.remote_addr,
            )
        return response

    # === Frontend ===
    @app.route("/")
    def index():
        """Serve frontend interface."""
        from flask import render_template
        return render_template("index.html")

    # === Health Checks ===
    @app.route("/healthz")
    def healthz():
        """Kubernetes liveness probe."""
        return {"status": "healthy"}, 200

    @app.route("/readyz")
    def readyz():
        """Kubernetes readiness probe."""
        # Check DB
        try:
            from backend.database import get_engine
            from sqlalchemy import text
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
                conn.commit()
        except Exception as e:
            return {"status": "unready", "error": str(e)}, 503

        # Check Redis
        if app.redis_client:
            try:
                app.redis_client.ping()
            except:
                return {"status": "unready", "error": "redis_down"}, 503

        return {"status": "ready"}, 200

    # === Metrics (Prometheus) ===
    if app.config.get("ENABLE_METRICS", True):
        from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

        @app.route("/metrics")
        def metrics():
            """Prometheus metrics endpoint."""
            return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}

    logger.info(f"App created with config: {config_name}")
    return app


def _setup_logging(app: Flask) -> None:
    """Configure structured logging.

    Args:
        app: Flask application instance
    """
    log_level = app.config.get("LOG_LEVEL", "INFO")
    log_format = app.config.get("LOG_FORMAT")

    # Create logs directory
    logs_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs")
    os.makedirs(logs_dir, exist_ok=True)

    # File handler with rotation
    file_handler = RotatingFileHandler(
        filename=os.path.join(logs_dir, "competeai.log"),
        maxBytes=50 * 1024 * 1024,  # 50MB
        backupCount=10,
    )
    file_handler.setFormatter(logging.Formatter(log_format))
    file_handler.setLevel(getattr(logging, log_level.upper()))

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(logging.Formatter(log_format))
    console_handler.setLevel(getattr(logging, log_level.upper()))

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper()))
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    # Flask logger
    app.logger.handlers = []
    app.logger.setLevel(getattr(logging, log_level.upper()))
    app.logger.addHandler(file_handler)
    app.logger.addHandler(console_handler)


def _register_blueprints(app: Flask) -> None:
    """Register all blueprints.

    Args:
        app: Flask application instance
    """
    from backend.routes.analyze import analyze_bp
    from backend.routes.auth import auth_bp
    from backend.routes.admin import admin_bp
    from backend.routes.api_v2 import api_v2_bp

    # API v1 (existing)
    app.register_blueprint(analyze_bp, url_prefix="/api/v1")

    # Auth
    app.register_blueprint(auth_bp, url_prefix="/auth")

    # Admin
    app.register_blueprint(admin_bp, url_prefix="/admin")

    # API v2 (enhanced)
    app.register_blueprint(api_v2_bp, url_prefix="/api/v2")

    logger.info("Blueprints registered")


def _register_error_handlers(app: Flask) -> None:
    """Register global error handlers.

    Args:
        app: Flask application instance
    """
    @app.errorhandler(400)
    def bad_request(error):
        app.logger.warning(f"Bad request: {error}")
        return {
            "error": "Bad request",
            "message": str(error),
            "status_code": 400,
        }, 400

    @app.errorhandler(404)
    def not_found(error):
        app.logger.warning(f"Not found: {request.path}")
        return {
            "error": "Not found",
            "message": "The requested resource was not found",
            "status_code": 404,
        }, 404

    @app.errorhandler(429)
    def rate_limit_exceeded(error):
        app.logger.warning(f"Rate limit exceeded: {request.remote_addr}")
        return {
            "error": "Rate limit exceeded",
            "message": "Too many requests. Please try again later.",
            "status_code": 429,
        }, 429

    @app.errorhandler(500)
    def internal_error(error):
        app.logger.error(f"Internal server error: {error}", exc_info=True)
        return {
            "error": "Internal server error",
            "message": "An unexpected error occurred" if not app.config["DEBUG"] else str(error),
            "status_code": 500,
        }, 500

    @app.errorhandler(Exception)
    def handle_exception(e):
        """Handle unhandled exceptions."""
        if isinstance(e, HTTPException):
            return {
                "error": e.name,
                "message": e.description,
                "status_code": e.code,
            }, e.code

        app.logger.error(f"Unhandled exception: {e}", exc_info=True)
        return {
            "error": "Internal server error",
            "message": str(e) if app.config["DEBUG"] else "An unexpected error occurred",
            "status_code": 500,
        }, 500
