"""Admin routes for system management."""
import logging
from flask import Blueprint, request, jsonify
from functools import wraps
from backend.auth import require_role, UserRole
from backend.database import get_session, session_scope
from backend.models import User, Organization, Analysis, UsageLog
from backend.tasks import celery_app

logger = logging.getLogger(__name__)

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def admin_required(f):
    """Decorator to require admin or super_admin role."""
    @wraps(f)
    @require_role([UserRole.ADMIN, UserRole.SUPER_ADMIN])
    def decorated(*args, **kwargs):
        return f(*args, **kwargs)
    return decorated


# === User Management ===

@admin_bp.route("/users", methods=["GET"])
@admin_required
def list_users():
    """List all users (paginated)."""
    session = get_session()
    try:
        page = int(request.args.get("page", 1))
        per_page = min(int(request.args.get("per_page", 20)), 100)

        query = session.query(User)
        total = query.count()
        users = query.offset((page - 1) * per_page).limit(per_page).all()

        return jsonify({
            "users": [
                {
                    "id": str(u.id),
                    "email": u.email,
                    "full_name": u.full_name,
                    "role": u.role.value,
                    "is_active": u.is_active,
                    "created_at": u.created_at.isoformat(),
                }
                for u in users
            ],
            "total": total,
            "page": page,
            "per_page": per_page,
        })

    finally:
        session.close()


@admin_bp.route("/users/<user_id>/toggle", methods=["POST"])
@admin_required
def toggle_user(user_id):
    """Activate/deactivate user."""
    from uuid import UUID
    session = get_session()
    try:
        user = session.query(User).filter(User.id == UUID(user_id)).first()
        if not user:
            return jsonify({"error": "User not found"}), 404

        user.is_active = not user.is_active
        session.commit()
        logger.info(f"User {user.email} toggled to {user.is_active}")

        return jsonify({"id": str(user.id), "is_active": user.is_active})

    finally:
        session.close()


# === Organization Management ===

@admin_bp.route("/organizations", methods=["GET"])
@admin_required
def list_organizations():
    """List all organizations."""
    session = get_session()
    try:
        orgs = session.query(Organization).all()
        return jsonify({
            "organizations": [
                {
                    "id": str(o.id),
                    "name": o.name,
                    "slug": o.slug,
                    "tier": o.subscription_tier.value,
                    "analyses_count": len(o.analyses) if o.analyses else 0,
                    "created_at": o.created_at.isoformat(),
                }
                for o in orgs
            ]
        })
    finally:
        session.close()


@admin_bp.route("/organizations/<org_id>/upgrade", methods=["POST"])
@admin_required
def upgrade_organization(org_id):
    """Manually upgrade organization tier."""
    from uuid import UUID
    data = request.get_json()
    new_tier = data.get("tier", "").lower()

    valid_tiers = ["free", "starter", "pro", "enterprise"]
    if new_tier not in valid_tiers:
        return jsonify({"error": f"Invalid tier. Must be one of {valid_tiers}"}), 400

    session = get_session()
    try:
        from backend.models import SubscriptionTier
        org = session.query(Organization).filter(Organization.id == UUID(org_id)).first()
        if not org:
            return jsonify({"error": "Organization not found"}), 404

        org.subscription_tier = getattr(SubscriptionTier, new_tier.upper())
        session.commit()
        logger.info(f"Organization {org.name} upgraded to {new_tier}")

        return jsonify({"id": str(org.id), "tier": org.subscription_tier.value})

    finally:
        session.close()


# === Analytics Dashboard ===

@admin_bp.route("/stats", methods=["GET"])
@admin_required
def system_stats():
    """Get system statistics for admin dashboard."""
    session = get_session()
    try:
        from sqlalchemy import func
        from backend.models import AnalysisStatus

        stats = {
            "users": {
                "total": session.query(func.count(User.id)).scalar(),
                "active": session.query(func.count(User.id)).filter(User.is_active == True).scalar(),
            },
            "analyses": {
                "total": session.query(func.count(Analysis.id)).scalar(),
                "completed": session.query(func.count(Analysis.id)).filter(Analysis.status == AnalysisStatus.COMPLETED).scalar(),
                "failed": session.query(func.count(Analysis.id)).filter(Analysis.status == AnalysisStatus.FAILED).scalar(),
                "avg_duration": session.query(func.avg(Analysis.elapsed_seconds)).scalar(),
            },
            "organizations": {
                "total": session.query(func.count(Organization.id)).scalar(),
                "by_tier": {},
            },
        }

        # Count by tier
        for tier in ["free", "starter", "pro", "enterprise"]:
            from backend.models import SubscriptionTier
            count = session.query(func.count(Organization.id)).filter(
                Organization.subscription_tier == getattr(SubscriptionTier, tier.upper())
            ).scalar()
            stats["organizations"]["by_tier"][tier] = count

        return jsonify(stats)

    finally:
        session.close()


# === Celery Monitoring ===

@admin_bp.route("/tasks", methods=["GET"])
@admin_required
def list_tasks():
    """List active Celery tasks."""
    inspect = celery_app.control.inspect()
    active = inspect.active() or {}
    scheduled = inspect.scheduled() or {}
    reserved = inspect.reserved() or {}

    return jsonify({
        "active": active,
        "scheduled": scheduled,
        "reserved": reserved,
    })


@admin_bp.route("/tasks/<task_id>/revoke", methods=["POST"])
@admin_required
def revoke_task(task_id):
    """Revoke a Celery task."""
    celery_app.control.revoke(task_id, terminate=True)
    logger.info(f"Task {task_id} revoked by admin")
    return jsonify({"revoked": task_id})


# === Cache Management ===

@admin_bp.route("/cache/stats", methods=["GET"])
@admin_required
def cache_stats():
    """Get Redis cache statistics."""
    from backend.cache import get_cache_stats
    stats = get_cache_stats()
    return jsonify(stats)


@admin_bp.route("/cache/invalidate", methods=["POST"])
@admin_required
def invalidate_cache():
    """Invalidate cache patterns."""
    data = request.get_json() or {}
    pattern = data.get("pattern", "competeai:*")

    from backend.cache import invalidate_cache
    deleted = invalidate_cache(pattern)
    return jsonify({"pattern": pattern, "keys_deleted": deleted})


# === Search Cache (DB) ===

@admin_bp.route("/search-cache/cleanup", methods=["POST"])
@admin_required
def cleanup_search_cache():
    """Trigger cleanup of expired search cache entries."""
    from backend.tasks import cleanup_expired_cache
    result = cleanup_expired_cache.delay()
    return jsonify({"task_id": result.id})


# === Usage Reports ===

@admin_bp.route("/usage", methods=["GET"])
@admin_required
def usage_report():
    """Generate usage report for all organizations."""
    from datetime import datetime, timedelta

    period = request.args.get("period", "30d")
    if period == "7d":
        days = 7
    elif period == "30d":
        days = 30
    elif period == "90d":
        days = 90
    else:
        days = 30

    session = get_session()
    try:
        from sqlalchemy import func
        from datetime import timedelta

        cutoff = datetime.utcnow() - timedelta(days=days)

        # Usage per org
        usage = session.query(
            UsageLog.organization_id,
            func.count(UsageLog.id).label("total_logs"),
            func.sum(UsageLog.analyses_count).label("total_analyses"),
            func.sum(UsageLog.groq_tokens_used).label("total_tokens"),
            func.sum(UsageLog.groq_cost_usd).label("total_cost"),
        ).filter(
            UsageLog.date >= cutoff
        ).group_by(UsageLog.organization_id).all()

        return jsonify({
            "period_days": days,
            "usage": [
                {
                    "org_id": str(u.organization_id),
                    "logs": u.total_logs,
                    "analyses": int(u.total_analyses or 0),
                    "tokens": int(u.total_tokens or 0),
                    "cost_usd": float(u.total_cost or 0),
                }
                for u in usage
            ],
        })

    finally:
        session.close()
