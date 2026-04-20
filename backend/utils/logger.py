"""Structured logging utilities for CompeteAI."""
import logging
import sys
from typing import Any, Dict, Optional
import json
from datetime import datetime


class StructuredFormatter(logging.Formatter):
    """JSON structured log formatter."""

    def format(self, record: logging.LogRecord) -> str:
        """Format log record as JSON.

        Args:
            record: Log record

        Returns:
            JSON formatted log string
        """
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Include exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        # Include extra fields
        for key, value in record.__dict__.items():
            if key not in [
                "name", "msg", "args", "created", "msecs", "relativeCreated",
                "levelname", "levelno", "pathname", "filename", "module",
                "exc_info", "exc_text", "stack_info", "lineno", "funcName",
                "processName", "process", "threadName", "thread", "message"
            ]:
                log_data[key] = value

        return json.dumps(log_data, default=str)


def get_logger(
    name: str,
    level: str = "INFO",
    structured: bool = True,
) -> logging.Logger:
    """Get a configured logger instance.

    Args:
        name: Logger name (usually __name__)
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        structured: Whether to use JSON structured formatting

    Returns:
        Configured logger
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))

    # Avoid adding handlers multiple times
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)

        if structured:
            formatter = StructuredFormatter()
        else:
            formatter = logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
            )

        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return logger


def log_request(
    logger: logging.Logger,
    method: str,
    path: str,
    status_code: int,
    duration_ms: float,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> None:
    """Log HTTP request details in structured format.

    Args:
        logger: Logger instance
        method: HTTP method
        path: Request path
        status_code: Response status code
        duration_ms: Request duration in milliseconds
        user_agent: User agent string (optional)
        ip_address: Client IP address (optional)
    """
    extra = {
        "request_method": method,
        "request_path": path,
        "response_status": status_code,
        "duration_ms": round(duration_ms, 2),
    }

    if user_agent:
        extra["user_agent"] = user_agent
    if ip_address:
        extra["ip_address"] = ip_address

    if status_code >= 500:
        logger.error(f"HTTP {status_code} {method} {path}", extra=extra)
    elif status_code >= 400:
        logger.warning(f"HTTP {status_code} {method} {path}", extra=extra)
    else:
        logger.info(f"HTTP {status_code} {method} {path}", extra=extra)


def log_error(
    logger: logging.Logger,
    error: Exception,
    context: Optional[Dict[str, Any]] = None,
) -> None:
    """Log error with context.

    Args:
        logger: Logger instance
        error: Exception to log
        context: Additional context dictionary
    """
    extra = {"error_type": type(error).__name__, "error_message": str(error)}
    if context:
        extra.update(context)

    logger.error(f"Error occurred: {error}", extra=extra, exc_info=True)
