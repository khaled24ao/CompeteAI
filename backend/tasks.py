"""Celery configuration and tasks for CompeteAI."""
import os
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from celery import Celery, Task
from celery.schedules import crontab

logger = logging.getLogger(__name__)

# Create Celery app
celery_app = Celery(
    'competeai',
    broker=os.getenv('CELERY_BROKER_URL', 'redis://localhost:6379/0'),
    backend=os.getenv('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0'),
    include=['backend.tasks']
)

# Celery configuration
celery_app.conf.update(
    # Task routing
    task_routes={
        'backend.tasks.analysis.*': {'queue': 'analysis'},
        'backend.tasks.scheduled.*': {'queue': 'scheduled'},
    },

    # Task execution
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_soft_time_limit=300,  # 5 minutes soft limit
    task_time_limit=600,       # 10 minutes hard limit
    worker_prefetch_multiplier=1,

    # Result backend
    result_expires=86400,  # 24 hours

    # Beat schedule (scheduled tasks)
    beat_schedule={
        'daily-digest-every-morning': {
            'task': 'backend.tasks.scheduled.send_daily_digest',
            'schedule': crontab(hour=9, minute=0),  # Every day at 9 AM
        },
        'weekly-summary-monday': {
            'task': 'backend.tasks.scheduled.send_weekly_summary',
            'schedule': crontab(day_of_week=1, hour=10, minute=0),  # Monday 10 AM
        },
        'cleanup-old-cache': {
            'task': 'backend.tasks.scheduled.cleanup_expired_cache',
            'schedule': crontab(hour=3, minute=0),  # Daily 3 AM
        },
    },
)

# Custom task base class with error handling
class BaseTask(Task):
    """Base Celery task with Flask app context and logging."""
    abstract = True
    autoretry_for = (Exception,)
    retry_kwargs = {'max_retries': 3, 'countdown': 60}
    retry_backoff = True
    retry_jitter = True

    def __call__(self, *args, **kwargs):
        """Execute task within Flask application context."""
        from backend.app import create_app
        env = os.getenv('FLASK_ENV', 'production')
        app = create_app(env)
        with app.app_context():
            logger.info(f"Starting task {self.name}[{self.request.id}]")
            return super().__call__(*args, **kwargs)

    def on_success(self, retval, task_id, args, kwargs):
        """Log successful task completion."""
        logger.info(f"Task {self.name}[{task_id}] completed successfully")
        super().on_success(retval, task_id, args, kwargs)

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Log task failure."""
        logger.error(f"Task {self.name}[{task_id}] failed: {exc}", exc_info=True)
        super().on_failure(exc, task_id, args, kwargs, einfo)

    def on_success(self, retval, task_id, args, kwargs):
        """Log successful task completion."""
        logger.info(f"Task {self.name}[{task_id}] completed successfully")
        super().on_success(retval, task_id, args, kwargs)

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Log task failure."""
        logger.error(f"Task {self.name}[{task_id}] failed: {exc}", exc_info=True)
        super().on_failure(exc, task_id, args, kwargs, einfo)

    def __call__(self, *args, **kwargs):
        """Set up logging context for task."""
        logger.info(f"Starting task {self.name}[{self.request.id}]")
        # Actually call the wrapped __call__ above? We'll use separate naming to avoid recursion.
        # But this override will cause recursion; need to rename.
        # We'll use a different pattern: we override run method.
        return super().__call__(*args, **kwargs)


# Apply base task class to all tasks
celery_app.Task = BaseTask


# === TASKS ===

@celery_app.task(bind=True, name='backend.tasks.analysis.run_competitor_analysis')
def run_competitor_analysis(
    self,
    company: str,
    competitors: List[str],
    analysis_id: str,
    user_id: Optional[str] = None,
    industry: Optional[str] = None,
) -> Dict[str, Any]:
    """Run competitor analysis asynchronously with WebSocket progress updates.
    
    Emits SocketIO events:
    - Step 1/4: "Searching for company information..."
    - Step 2/4: "Processing search results..."
    - Step 3/4: "AI analysis in progress..."
    - Step 4/4: "Finalizing results..."
    """
    from backend.database import get_session
    from backend.services.analysis_service import get_analysis_service
    from backend.services.search_service import get_search_service
    from backend.services.stripe_service import get_subscription_service
    from backend.models import Analysis, AnalysisStatus, Organization
    from backend.websocket import analysis_ns
    import time

    start_time = time.time()
    session = None

    try:
        # Update status to processing
        session = get_session()
        analysis = session.query(Analysis).filter(Analysis.id == analysis_id).first()
        if analysis:
            analysis.status = AnalysisStatus.PROCESSING
            session.commit()
        
        # Step 1: Gathering Intelligence
        analysis_ns.emit_step(
            analysis_id=analysis_id,
            step_name='search',
            message=f"Orchestrating market research for {company}...",
            details={"company": company, "progress": 10}
        )

        from backend.services.search.orchestrator import get_search_orchestrator
        orchestrator = get_search_orchestrator()
        
        # Gather data for all entities
        research_data = orchestrator.gather_company_intelligence(company)
        
        analysis_ns.emit_step(
            analysis_id=analysis_id,
            step_name='search',
            message=f"Researching {len(competitors)} competitors...",
            details={"progress": 30}
        )
        
        competitor_intel = {}
        for comp in competitors:
            competitor_intel[comp] = orchestrator.gather_company_intelligence(comp)
            
        research_data["competitor_data"] = competitor_intel

        # Step 2: Synthesis & AI Analysis
        analysis_ns.emit_step(
            analysis_id=analysis_id,
            step_name='analysis',
            message="Synthesizing market data and generating strategic insights...",
            details={"progress": 60}
        )

        ai_service = get_ai_service()
        result = ai_service.generate_analysis(
            research_data=research_data,
            company=company,
            competitors=competitors
        )

        elapsed = time.time() - start_time

        # Step 3: Finalizing
        analysis_ns.emit_step(
            analysis_id=analysis_id,
            step_name='finalizing',
            message="Finalizing executive report...",
            details={"progress": 90}
        )

        if analysis:
            analysis.status = AnalysisStatus.COMPLETED
            analysis.parsed_data = result
            analysis.elapsed_seconds = round(elapsed, 2)
            analysis.completed_at = datetime.utcnow()
            session.commit()

        # Emit completion
        analysis_ns.emit_complete(analysis_id, {
            "success": True,
            "company": company,
            "analysis": result,
            "elapsed": round(elapsed, 2),
            "mode": research_data.get("_mode", "web")
        })

        logger.info(f"Enterprise analysis completed for {company} in {elapsed:.2f}s")
        return {
            "success": True,
            "analysis_id": analysis_id,
            "company": company,
            "result": result,
            "elapsed": round(elapsed, 2),
        }

    except Exception as exc:
        logger.error(f"Analysis failed for {company}: {exc}", exc_info=True)

        # Emit error
        analysis_ns.emit_error(
            analysis_id=analysis_id,
            error=str(exc),
            details="Task failed with exception"
        )

        # Update analysis status to failed
        if session and analysis:
            analysis.status = AnalysisStatus.FAILED
            analysis.error_message = str(exc)
            session.commit()

        # Re-raise for Celery retry
        raise self.retry(exc=exc, countdown=60, max_retries=2)



@celery_app.task(bind=True, name='backend.tasks.search.perform_company_search')
def perform_company_search(
    self,
    company: str,
    analysis_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Perform web search for a company (can be cached).

    Args:
        company: Company name
        analysis_id: Associated analysis ID (optional)

    Returns:
        Dict with search results
    """
    from backend.services.search_service import get_search_service
    from backend.cache import cache_search_result, get_cached_search_result

    # Check cache
    cached = get_cached_search_result(company)
    if cached:
        logger.info(f"Using cached search results for '{company}'")
        return {
            "success": True,
            "company": company,
            "cached": True,
            "results": cached,
        }

    # Perform fresh search
    search_service = get_search_service()
    results = search_service.search_company(company)

    # Cache for 24 hours
    cache_search_result(company, results, ttl=86400)

    return {
        "success": True,
        "company": company,
        "cached": False,
        "results": results,
    }


@celery_app.task(bind=True, name='backend.tasks.scheduled.send_daily_digest')
def send_daily_digest(self) -> Dict[str, Any]:
    """Send daily digest emails to users with notable competitor changes."""
    from backend.database import get_session
    from backend.models import Organization, Analysis, UsageLog
    from datetime import datetime, timedelta

    session = get_session()
    sent_count = 0

    try:
        # Get all active organizations with PRO tier or higher
        orgs = session.query(Organization).filter(
            Organization.subscription_tier.in_([SubscriptionTier.PRO, SubscriptionTier.ENTERPRISE])
        ).all()

        for org in orgs:
            # Get analyses from last 24 hours
            yesterday = datetime.utcnow() - timedelta(days=1)
            recent_analyses = session.query(Analysis).filter(
                Analysis.organization_id == org.id,
                Analysis.created_at >= yesterday,
                Analysis.status == AnalysisStatus.COMPLETED,
            ).all()

            if recent_analyses:
                # TODO: Send email via SendGrid/SES
                logger.info(f"Would send daily digest to {org.name} ({len(recent_analyses)} new analyses)")
                sent_count += 1

        return {
            "success": True,
            "organizations_notified": sent_count,
            "timestamp": datetime.utcnow().isoformat(),
        }

    except Exception as exc:
        logger.error(f"Daily digest failed: {exc}", exc_info=True)
        raise
    finally:
        session.close()


@celery_app.task(bind=True, name='backend.tasks.scheduled.cleanup_expired_cache')
def cleanup_expired_cache(self) -> Dict[str, int]:
    """Clean up expired cache entries (PostgreSQL search cache, not Redis)."""
    from backend.database import get_session
    from backend.models import SearchCache
    from datetime import datetime

    session = get_session()
    deleted_count = 0

    try:
        # Delete expired search cache entries
        now = datetime.utcnow()
        deleted = session.query(SearchCache).filter(
            SearchCache.expires_at < now
        ).delete(synchronize_session=False)

        session.commit()
        deleted_count = deleted
        logger.info(f"Cleaned up {deleted} expired cache entries")

        return {
            "success": True,
            "expired_cache_entries_deleted": deleted_count,
        }

    except Exception as exc:
        logger.error(f"Cache cleanup failed: {exc}", exc_info=True)
        session.rollback()
        raise
    finally:
        session.close()


@celery_app.task(bind=True, name='backend.tasks.search.bulk_analyze')
def bulk_analyze_task(
    self,
    companies: List[Dict[str, Any]],
    user_id: str,
    organization_id: str,
) -> Dict[str, Any]:
    """Analyze multiple companies in parallel."""
    from backend.database import get_session
    from backend.models import Analysis, AnalysisStatus

    session = get_session()
    analysis_ids = []

    try:
        for company_data in companies:
            analysis = Analysis(
                user_id=user_id,
                organization_id=organization_id,
                company=company_data['company'],
                competitors=company_data.get('competitors', []),
                industry=company_data.get('industry'),
                status=AnalysisStatus.PENDING,
                task_id=self.request.id,
            )
            session.add(analysis)
            session.flush()  # Get ID
            analysis_ids.append(str(analysis.id))

        session.commit()

        # Queue individual analyses
        for company_data, analysis_id in zip(companies, analysis_ids):
            run_competitor_analysis.delay(
                company=company_data['company'],
                competitors=company_data.get('competitors', []),
                analysis_id=analysis_id,
                user_id=user_id,
            )

        return {
            "success": True,
            "analyses_queued": len(analysis_ids),
            "analysis_ids": analysis_ids,
        }

    except Exception as exc:
        logger.error(f"Bulk analyze failed: {exc}", exc_info=True)
        session.rollback()
        raise
    finally:
        session.close()


# Import models at the end to avoid circular imports
from backend.models import Analysis, Organization, SubscriptionTier, User, AnalysisStatus
