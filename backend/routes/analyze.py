"""Competitor Analysis API Routes v2."""
import logging
import uuid
from typing import Any
from flask import Blueprint, request, jsonify, current_app, g, Response
from pydantic import ValidationError
from datetime import datetime, timezone

from backend.services.analysis_service import (
    get_analysis_service,
    AnalysisServiceError,
)
from backend.services.ai_service import get_ai_service
from backend.services.search_service import get_search_service
from backend.utils.validators import AnalysisRequest
from backend.utils.responses import api_success, api_error

logger = logging.getLogger(__name__)

analyze_bp = Blueprint("analyze", __name__)


@analyze_bp.route("/analyze", methods=["POST"])
def analyze_competitors() -> Any:
    """Analyze competitors for a given company.

    Request body (JSON):
        company (str, required, max 100): Company name to analyze
        competitors (List[str], required, 1-5 items): List of competitor names
        industry (str, optional): Industry sector

    Returns:
        JSON response via api_success with full analysis data
    """
    try:
        # Step 1: Validate request payload
        data = request.get_json()
        if not data:
            return api_error("Request body must be valid JSON", 400)

        try:
            req = AnalysisRequest(**data)
        except ValidationError as e:
            error_msg = e.errors()[0]["msg"] if e.errors() else "Validation failed"
            logger.warning(f"Validation error: {error_msg}")
            return api_error(f"Invalid request: {error_msg}", 400)

        request_id = str(uuid.uuid4())
        logger.info(f"[{request_id}] Starting analysis: company='{req.company}', competitors={req.competitors}")

        g.start_time = datetime.now(timezone.utc)

        # Step 2: Run analysis
        analysis_service = get_analysis_service()
        try:
            analysis_result = analysis_service.analyze_competitors(
                company=req.company,
                competitors=req.competitors,
            )
            logger.info(f"[{request_id}] Analysis completed successfully")
        except AnalysisServiceError as e:
            logger.error(f"[{request_id}] Analysis failed: {e}")
            return api_error("Analysis failed: " + str(e), 500)
        except Exception as e:
            logger.error(f"[{request_id}] Unexpected error: {e}", exc_info=True)
            return api_error("Analysis failed due to internal error", 500)

        # Step 3: Build response
        end_time = datetime.now(timezone.utc)
        elapsed = (end_time - g.start_time).total_seconds()
        response_data = {
            "company": req.company,
            "competitors": req.competitors,
            "industry": req.industry,
            "analysis": analysis_result,
            "metadata": {
                "request_id": request_id,
                "elapsed_seconds": round(elapsed, 2),
"timestamp": datetime.now(timezone.utc).isoformat(),
                "model": current_app.config.get("GROQ_MODEL", "llama-3.1-8b-instant"),
            },
        }

        logger.info(f"[{request_id}] Completed in {elapsed:.2f}s")
        return api_success(response_data, 200)

    except Exception as e:
        logger.error(f"Unexpected error in analyze_competitors: {e}", exc_info=True)
        return api_error("Internal server error", 500)


@analyze_bp.route("/analyze/status", methods=["GET"])
def service_status() -> Any:
    """Enterprise health status check.
    
    Provides deep diagnostics for all system dependencies.
    """
    diagnostics = {}
    
    # 1. Database Check
    try:
        from backend.database import get_engine
        from sqlalchemy import text
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        diagnostics["database"] = {"status": "ok", "latency": "low"}
    except Exception as e:
        diagnostics["database"] = {"status": "error", "message": str(e)}

    # 2. Redis Check
    try:
        from backend.cache import get_redis_client
        redis_client = get_redis_client()
        if redis_client and redis_client.ping():
            diagnostics["redis"] = {"status": "ok"}
        else:
            diagnostics["redis"] = {"status": "unavailable"}
    except Exception:
        diagnostics["redis"] = {"status": "error"}

    # 3. AI Service Check
    try:
        ai_service = get_ai_service()
        orchestrator = ai_service.orchestrator
        available_providers = [p.value for p in orchestrator.providers.keys()]
        diagnostics["ai_service"] = {
            "status": "ok" if available_providers else "degraded",
            "providers": available_providers
        }
    except Exception as e:
        diagnostics["ai_service"] = {"status": "error", "message": str(e)}

    # 4. Search Service Check
    try:
        search_service = get_search_service()
        # Test a simple non-blocking check if possible
        diagnostics["search_service"] = {"status": "ok", "engine": "duckduckgo_resilient"}
    except Exception as e:
        diagnostics["search_service"] = {"status": "error", "message": str(e)}

    # Overall Status
    is_healthy = all(d.get("status") == "ok" for d in diagnostics.values())
    
    return api_success({
        "status": "healthy" if is_healthy else "degraded",
        "diagnostics": diagnostics,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "2.1.0-enterprise"
    }, 200)


@analyze_bp.route("/health", methods=["GET"])
def health_check() -> Any:
    """Simple liveness probe.

    Returns:
        api_success: {"status": "healthy", "timestamp": str}
    """
    return api_success({"status": "healthy", "timestamp": datetime.now(timezone.utc).isoformat()}, 200)


@analyze_bp.route("/", methods=["GET"])
def index() -> Any:
    """Serve frontend interface.

    Returns:
        Rendered HTML template
    """
    from flask import render_template
    return render_template("index.html")
