"""Standardized API responses for CompeteAI."""
from datetime import datetime
from flask import jsonify
from typing import Any, Dict, Optional


def api_success(
    data: Any,
    status_code: int = 200,
    message: str = "Success",
) -> tuple:
    """Create a standard success response.

    Args:
        data: Response data
        status_code: HTTP status code
        message: Success message

    Returns:
        Tuple of (response_json, status_code)
    """
    response = {
        "success": True,
        "message": message,
        "data": data,
        "timestamp": datetime.utcnow().isoformat(),
    }
    return jsonify(response), status_code


def api_error(
    message: str,
    status_code: int = 400,
    details: Optional[Dict[str, Any]] = None,
) -> tuple:
    """Create a standard error response.

    Args:
        message: Error message
        status_code: HTTP status code
        details: Optional error details

    Returns:
        Tuple of (response_json, status_code)
    """
    response = {
        "success": False,
        "error": message,
        "timestamp": datetime.utcnow().isoformat(),
    }
    if details:
        response["details"] = details
    return jsonify(response), status_code


def validation_error(
    errors: list,
    message: str = "Validation failed",
) -> tuple:
    """Create a validation error response.

    Args:
        errors: List of validation errors
        message: Error message

    Returns:
        Tuple of (response_json, status_code)
    """
    return api_error(
        message=message,
        status_code=422,
        details={"validation_errors": errors},
    )
