"""API v2 - Enhanced endpoints with advanced features."""
import logging
from flask import Blueprint, request, jsonify
from pydantic import ValidationError

from backend.auth import get_current_user, require_role, require_subscription, UserRole, SubscriptionTier
from backend.database import get_session, session_scope
from backend.models import Analysis, AnalysisStatus, Organization, OrganizationMember, UsageLog
from backend.services.enhanced_analysis import EnhancedAnalysisService
from backend.services.ai_orchestrator import get_ai_orchestrator
from backend.websocket import analysis_ns
from backend.tasks import run_competitor_analysis, bulk_analyze_task
from backend.cache import cache_result

logger = logging.getLogger(__name__)

api_v2_bp = Blueprint("api_v2", __name__)


# === Enhanced Analysis ===

@api_v2_bp.route("/analyze", methods=["POST"])
@require_role([UserRole.ANALYST, UserRole.ADMIN])
def analyze_v2():
    """Enhanced analysis endpoint with async support.

    Request body:
        company: str
        competitors: List[str]
        industry: Optional[str]
        analysis_type: Optional[str] = "standard"
        async_mode: Optional[bool] = False

    Returns:
        Analysis result or task ID if async
    """
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "Request body required"}), 400

        company = data.get("company", "").strip()
        competitors = data.get("competitors", [])
        industry = data.get("industry", "").strip() or None
        analysis_type = data.get("analysis_type", "standard")
        async_mode = data.get("async_mode", False)

        # Validation
        if not company or len(company) > 100:
            return jsonify({"error": "Invalid company name"}), 400
        if not competitors or len(competitors) > 20:
            return jsonify({"error": "Must have 1-20 competitors"}), 400
        if analysis_type not in ["standard", "deep_dive", "pricing", "trends"]:
            return jsonify({"error": "Invalid analysis_type"}), 400

        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required"}), 401

        session = get_session()
        try:
            # Get user org
            member = session.query(OrganizationMember).filter(
                OrganizationMember.user_id == user.id,
                OrganizationMember.is_owner == True
            ).first()
            if not member:
                return jsonify({"error": "No organization found"}), 403

            org = session.query(Organization).filter(Organization.id == member.organization_id).first()

            # Check quota
            if org.max_analyses_per_month >= 0:
                # Query usage this month
                from datetime import datetime, timedelta
                month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                used = session.query(Analysis).filter(
                    Analysis.organization_id == org.id,
                    Analysis.created_at >= month_start,
                    Analysis.status == AnalysisStatus.COMPLETED,
                ).count()
                if used >= org.max_analyses_per_month:
                    return jsonify({
                        "error": "Monthly analysis limit reached",
                        "limit": org.max_analyses_per_month,
                        "used": used,
                    }), 429

            # Create analysis record
            import uuid
            analysis = Analysis(
                id=uuid.uuid4(),
                user_id=user.id,
                organization_id=org.id,
                company=company,
                competitors=competitors,
                industry=industry,
                status=AnalysisStatus.PENDING,
                request_id=os.urandom(8).hex(),
            )
            session.add(analysis)
            session.commit()

            if async_mode:
                # Queue async task
                task = run_competitor_analysis.delay(
                    company=company,
                    competitors=competitors,
                    analysis_id=str(analysis.id),
                    user_id=str(user.id),
                    industry=industry,
                )
                analysis.task_id = task.id
                session.commit()

                return jsonify({
                    "analysis_id": str(analysis.id),
                    "task_id": task.id,
                    "status": "queued",
                    "websocket_room": f"analysis_{analysis.id}",
                }), 202

            else:
                # Synchronous - run directly (for testing)
                enhanced = EnhancedAnalysisService()
                result = enhanced.analyze_with_predictions(company, competitors)

                analysis.status = AnalysisStatus.COMPLETED
                analysis.parsed_data = result
                analysis.completed_at = datetime.utcnow()
                session.commit()

                return jsonify({
                    "analysis_id": str(analysis.id),
                    "company": company,
                    "result": result,
                }), 200

        finally:
            session.close()

    except Exception as e:
        logger.error(f"Analysis v2 error: {e}", exc_info=True)
        return jsonify({"error": "Analysis failed", "details": str(e)}), 500


@api_v2_bp.route("/analysis/<analysis_id>", methods=["GET"])
@require_role([UserRole.ANALYST, UserRole.ADMIN])
def get_analysis(analysis_id):
    """Get analysis by ID."""
    from uuid import UUID

    user = get_current_user()
    session = get_session()
    try:
        analysis = session.query(Analysis).filter(Analysis.id == UUID(analysis_id)).first()
        if not analysis:
            return jsonify({"error": "Analysis not found"}), 404

        # Authorization: user must own this analysis or be org admin
        if analysis.user_id != user.id:
            member = session.query(OrganizationMember).filter(
                OrganizationMember.user_id == user.id,
                OrganizationMember.organization_id == analysis.organization_id,
            ).first()
            if not member:
                return jsonify({"error": "Not authorized"}), 403

        return jsonify({
            "id": str(analysis.id),
            "company": analysis.company,
            "competitors": analysis.competitors,
            "industry": analysis.industry,
            "status": analysis.status.value,
            "result": analysis.parsed_data,
            "created_at": analysis.created_at.isoformat(),
            "completed_at": analysis.completed_at.isoformat() if analysis.completed_at else None,
            "elapsed_seconds": analysis.elapsed_seconds,
            "tokens_used": analysis.tokens_used,
        })

    finally:
        session.close()


@api_v2_bp.route("/history", methods=["GET"])
@require_role([UserRole.ANALYST])
def get_analysis_history():
    """Get user's analysis history."""
    import uuid
    user = get_current_user()
    page = int(request.args.get("page", 1))
    per_page = min(int(request.args.get("per_page", 20)), 50)

    session = get_session()
    try:
        query = session.query(Analysis).filter(Analysis.user_id == user.id)
        total = query.count()
        analyses = query.order_by(Analysis.created_at.desc()) \
            .offset((page - 1) * per_page) \
            .limit(per_page) \
            .all()

        return jsonify({
            "analyses": [
                {
                    "id": str(a.id),
                    "company": a.company,
                    "competitors": a.competitors,
                    "status": a.status.value,
                    "created_at": a.created_at.isoformat(),
                    "elapsed_seconds": a.elapsed_seconds,
                }
                for a in analyses
            ],
            "total": total,
            "page": page,
            "per_page": per_page,
        })

    finally:
        session.close()


# === Enhanced AI Endpoints ===

@api_v2_bp.route("/predict", methods=["POST"])
@require_subscription(SubscriptionTier.PRO)
def predict_market():
    """Predict market position for a company."""
    user = get_current_user()
    data = request.get_json()
    company = data.get("company", "").strip()
    competitors = data.get("competitors", [])
    months_ahead = int(data.get("months_ahead", 6))

    if not company or not competitors:
        return jsonify({"error": "Company and competitors required"}), 400

    enhanced = EnhancedAnalysisService()
    result = enhanced.analyze_with_predictions(company, competitors, months_ahead)

    return jsonify(result), 200


@api_v2_bp.route("/benchmark", methods=["POST"])
@require_subscription(SubscriptionTier.PRO)
def benchmark():
    """Benchmark company against industry averages."""
    user = get_current_user()
    data = request.get_json()
    company = data.get("company", "").strip()
    industry = data.get("industry", "").strip()
    competitors = data.get("competitors", [])

    if not company or not industry:
        return jsonify({"error": "Company and industry required"}), 400

    enhanced = EnhancedAnalysisService()
    result = enhanced.benchmark_against_industry(company, industry, competitors)

    return jsonify(result), 200


@api_v2_bp.route("/pricing-analysis", methods=["POST"])
@require_subscription(SubscriptionTier.STARTER)
def pricing_analysis():
    """Extract and analyze pricing strategies."""
    user = get_current_user()
    data = request.get_json()
    company = data.get("company", "").strip()
    competitors = data.get("competitors", [])

    enhanced = EnhancedAnalysisService()
    result = enhanced.extract_pricing_strategies(company, competitors)

    return jsonify({"pricing_strategies": result}), 200


@api_v2_bp.route("/news-alerts", methods=["POST"])
@require_subscription(SubscriptionTier.PRO)
def news_alerts():
    """Monitor recent news for alerts."""
    user = get_current_user()
    data = request.get_json()
    company = data.get("company", "").strip()
    competitors = data.get("competitors", [])
    lookback_days = int(data.get("lookback_days", 1))

    enhanced = EnhancedAnalysisService()
    alerts = enhanced.monitor_news_alerts(company, competitors, lookback_days)

    return jsonify({"alerts": alerts, "count": len(alerts)}), 200


@api_v2_bp.route("/matrix", methods=["POST"])
@require_subscription(SubscriptionTier.PRO)
def competitive_matrix():
    """Generate 2D competitive positioning matrix."""
    user = get_current_user()
    data = request.get_json()
    companies = data.get("companies", [])
    dimensions = data.get("dimensions", ["Price", "Quality", "Features"])

    if len(companies) < 2:
        return jsonify({"error": "At least 2 companies required"}), 400

    enhanced = EnhancedAnalysisService()
    result = enhanced.generate_competitive_matrix(companies, dimensions)

    return jsonify(result), 200


# === Export Endpoints ===

@api_v2_bp.route("/export/<analysis_id>/<format>", methods=["GET"])
@require_role([UserRole.ANALYST])
def export_analysis(analysis_id, format):
    """Export analysis to various formats.

    Args:
        analysis_id: UUID of analysis
        format: pdf | json | csv | md
    """
    from uuid import UUID
    valid_formats = ["pdf", "json", "csv", "md"]
    if format not in valid_formats:
        return jsonify({"error": f"Invalid format. Must be one of {valid_formats}"}), 400

    session = get_session()
    try:
        analysis = session.query(Analysis).filter(Analysis.id == UUID(analysis_id)).first()
        if not analysis:
            return jsonify({"error": "Analysis not found"}), 404

        user = get_current_user()
        if analysis.user_id != user.id:
            return jsonify({"error": "Not authorized"}), 403

        enhanced = EnhancedAnalysisService()
        exports = enhanced.export_to_multiple_formats(analysis.parsed_data, [format])

        if format in exports:
            from flask import Response
            return Response(
                exports[format],
                mimetype={
                    "pdf": "application/pdf",
                    "json": "application/json",
                    "csv": "text/csv",
                    "md": "text/markdown",
                }[format],
                headers={
                    "Content-Disposition": f"attachment; filename=analysis-{analysis.company}.{format}"
                },
            )
        else:
            return jsonify({"error": "Export failed"}), 500

    finally:
        session.close()


# === Bulk Operations ===

@api_v2_bp.route("/bulk-analyze", methods=["POST"])
@require_subscription(SubscriptionTier.PRO)
def bulk_analyze():
    """Analyze multiple companies asynchronously.

    Request body:
        analyses: [
            {"company": "...", "competitors": [...], "industry": "..."},
            ...
        ]
    """
    user = get_current_user()
    data = request.get_json()
    analyses_data = data.get("analyses", [])

    if not analyses_data or len(analyses_data) > 10:
        return jsonify({"error": "Must analyze 1-10 companies"}), 400

    session = get_session()
    try:
        member = session.query(OrganizationMember).filter(
            OrganizationMember.user_id == user.id,
            OrganizationMember.is_owner == True
        ).first()
        if not member:
            return jsonify({"error": "No organization"}), 403

        # Queue bulk task
        from backend.tasks import bulk_analyze_task
        task = bulk_analyze_task.delay(
            companies=analyses_data,
            user_id=str(user.id),
            organization_id=str(member.organization_id),
        )

        return jsonify({
            "task_id": task.id,
            "analyses_queued": len(analyses_data),
        }), 202

    finally:
        session.close()


# === Model Switcher ===

@api_v2_bp.route("/models", methods=["GET"])
@require_role([UserRole.ANALYST])
def list_models():
    """List available AI models and their costs."""
    from backend.services.ai_orchestrator import AIOrchestrator
    orchestrator = AIOrchestrator()

    models = []
    for model_id, config in orchestrator.MODELS.items():
        models.append({
            "id": model_id,
            "name": config.name,
            "provider": config.provider.value,
            "tier": config.tier.value,
            "context_window": config.context_window,
            "cost_per_1k_input": config.cost_per_1k_input,
            "cost_per_1k_output": config.cost_per_1k_output,
            "latency_ms": config.latency_ms,
            "available": config.is_available and orchestrator.providers.get(config.provider, {}).is_available(),
        })

    return jsonify({"models": models})


@api_v2_bp.route("/models/use", methods=["POST"])
@require_subscription(SubscriptionTier.ENTERPRISE)
def use_specific_model():
    """Force analysis to use specific model (enterprise only)."""
    # Implementation: pass force_model parameter to orchestrator
    # This will be handled by the enhanced analysis service
    pass
