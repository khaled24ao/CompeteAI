"""Enterprise Search Orchestrator for CompeteAI."""
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime

from backend.services.search_service import get_search_service
from backend.services.enhanced_search import get_multi_search_service

logger = logging.getLogger(__name__)

class SearchOrchestrator:
    """Orchestrates multiple search providers with circuit breaking and smart fallbacks.
    
    This is the high-level interface for all data gathering in the application.
    """
    
    def __init__(self):
        self.ddg_service = get_search_service()
        self.multi_service = get_multi_search_service()
        logger.info("SearchOrchestrator initialized")

    def gather_company_intelligence(self, company: str) -> Dict[str, Any]:
        """Gathers Intelligence from multiple sources with automatic fallbacks.
        
        Flow:
        1. Try DuckDuckGo (Resilient mode)
        2. If fails/empty, try MultiSource (NewsAPI, Reddit etc)
        3. If still empty, return "Virtual Knowledge" markers for AI to use its internal training data.
        """
        logger.info(f"Orchestrating intelligence gathering for: {company}")
        
        # Step 1: Resilient Web Search
        intel = self.ddg_service.search_company(company)
        
        # Step 2: Enrichment (Try to get more news/social if possible)
        try:
            enriched = self.multi_service.search_company(company, include_sources=["newsapi", "reddit", "trustpilot"])
            # Merge enriched data into intel
            for key in ["news", "social", "trustpilot"]:
                if key in enriched and enriched[key]:
                    intel[key] = "\n\n".join([f"[{r['source'].upper()}] {r['title']}: {r['snippet']}" for r in enriched[key]])
        except Exception as e:
            logger.warning(f"Enrichment failed for {company}: {e}")

        # Step 3: Quality Check
        if not any(intel.values()):
            logger.warning(f"All search sources failed for {company}. Enabling Virtual Knowledge mode.")
            intel["_mode"] = "virtual_knowledge"
            intel["timestamp"] = datetime.utcnow().isoformat()
        else:
            intel["_mode"] = "real_time_web"
            intel["timestamp"] = datetime.utcnow().isoformat()
            
        return intel

# Singleton
_orchestrator = None

def get_search_orchestrator():
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = SearchOrchestrator()
    return _orchestrator
