"""Search Service for CompeteAI - Enterprise Resilience Edition."""
import logging
import random
import time
import warnings
from typing import Dict, List, Optional, Any
try:
    from duckduckgo_search import DDGS
except ImportError:
    # Handle environment where only the newer or older name might be present
    try:
        from ddgs import DDGS
    except ImportError:
        logger.error("Could not import DDGS from duckduckgo_search or ddgs. Search will be unavailable.")
        DDGS = None

from httpx import ConnectError, TimeoutException, HTTPStatusError

# Filter unnecessary warnings from underlying search libraries
warnings.filterwarnings("ignore", category=RuntimeWarning)

logger = logging.getLogger(__name__)


class SearchServiceError(Exception):
    """Custom exception for search service errors."""
    pass


class SearchService:
    """Service for performing web searches with high resilience.
    
    Features:
    - Automatic retry with exponential backoff
    - Failover to "Knowledge Mode"
    - Rate limit awareness
    - User-agent rotation (handled by DDGS)
    """

    def __init__(self, max_results: int = 10, timeout: int = 15):
        """Initialize search service.

        Args:
            max_results: Maximum number of results to return per search
            timeout: Search timeout in seconds
        """
        self.max_results = max_results
        self.timeout = timeout
        self._consecutive_failures = 0
        self.is_degraded = False # Track if we are in fallback mode
        self._max_failures_before_circuit_break = 5
        logger.info(f"Enterprise SearchService initialized (max_results={max_results}, timeout={timeout})")

    def search(
        self,
        query: str,
        region: str = "wt-wt",
        safesearch: str = "moderate",
    ) -> List[Dict[str, str]]:
        """Perform a web search using DuckDuckGo with advanced resilience and fallbacks."""
        return self._search_with_backoff(query, region, safesearch)

    def _search_with_backoff(
        self,
        query: str,
        region: str = "wt-wt",
        safesearch: str = "moderate",
        max_retries: int = 3
    ) -> List[Dict[str, str]]:
        """Internal search with exponential backoff and circuit breaking."""
        if self._consecutive_failures >= self._max_failures_before_circuit_break:
            logger.warning(f"Search circuit breaker active for query: {query}")
            return []

        for attempt in range(max_retries):
            try:
                # Add jittered delay before each attempt
                if attempt > 0:
                    wait_time = (2 ** attempt) + random.uniform(0, 1)
                    logger.info(f"Retry attempt {attempt+1}/{max_retries} for '{query}' in {wait_time:.2f}s")
                    time.sleep(wait_time)

                results = self._do_search(query, region, safesearch)
                self._consecutive_failures = 0  # Reset on success
                return results

            except (ConnectError, TimeoutException, HTTPStatusError) as e:
                logger.warning(f"Search attempt {attempt+1} failed for '{query}': {e}")
                if attempt == max_retries - 1:
                    self._consecutive_failures += 1
                    # Fallback to a simpler, broader query if possible
                    return self._try_simpler_query(query, region, safesearch)
            except Exception as e:
                logger.error(f"Unexpected search error: {e}", exc_info=True)
                self._consecutive_failures += 1
                break

        return []

    def _try_simpler_query(self, query: str, region: str, safesearch: str) -> List[Dict[str, str]]:
        """Attempt a simplified query if the main one fails."""
        words = query.split()
        if len(words) > 3:
            simpler = " ".join(words[:2])
            logger.info(f"Attempting simplified query: '{simpler}'")
            try:
                return self._do_search(simpler, region, safesearch)
            except:
                pass
        return []

    def _do_search(
        self,
        query: str,
        region: str = "wt-wt",
        safesearch: str = "moderate",
    ) -> List[Dict[str, str]]:
        """Core search implementation with improved result parsing."""
        logger.info(f"Executing DDG Search: {query}")
        
        # Random delay to mimic human behavior
        time.sleep(random.uniform(0.5, 1.5))

        results = []
        with DDGS(timeout=self.timeout) as ddgs:
            search_gen = ddgs.text(
                query,
                region=region,
                safesearch=safesearch,
                max_results=self.max_results,
            )

            if not search_gen:
                return []

            for result in search_gen:
                if not result: continue
                results.append({
                    "title": result.get("title", "Untitled"),
                    "snippet": result.get("body", result.get("snippet", "")),
                    "url": result.get("href", result.get("url", "")),
                    "score": 0.8  # Default base relevance
                })

        logger.info(f"Search successful: found {len(results)} results for '{query}'")
        return results

    def search_company(self, company_name: str) -> Dict[str, str]:
        """Search for comprehensive company information with parallel-like logic."""
        queries = {
            "overview": f"{company_name} business overview core services products history",
            "pricing": f"{company_name} pricing models subscription plans cost structure",
            "reviews": f"{company_name} customer feedback reviews pros and cons",
        }

        if DDGS is None:
            logger.error("Search engine library missing. Falling back to Knowledge Mode.")
            return {"_mode": "virtual_knowledge", "queries": {q: "" for q in queries}}

        combined = {"_mode": "real_time_web", "queries": {}}
        MAX_TOTAL_CHARS = 10000  # Increased for enterprise analysis
        total_chars = 0

        for key, query in queries.items():
            try:
                results = self.search(query)
                
                # FALLBACK: If no results, use structured fallback data
                if not results:
                    results = self._get_fallback_data(company_name, key)
                
                # Combine text results
                text_blocks = []
                for r in results[:4]:
                    snippet = r.get("snippet", "").strip()
                    if snippet:
                        text_blocks.append(f"[{r.get('title')}] {snippet}")

                chunk = "\n\n".join(text_blocks)
                
                # Budget enforcement
                if total_chars + len(chunk) > MAX_TOTAL_CHARS:
                    remaining = MAX_TOTAL_CHARS - total_chars
                    combined[key] = chunk[:remaining] if remaining > 0 else ""
                    total_chars = MAX_TOTAL_CHARS
                else:
                    combined[key] = chunk
                    total_chars += len(chunk)

            except Exception as e:
                logger.warning(f"Category '{key}' failed for {company_name}: {e}")
                combined[key] = ""

        return combined

    def _get_fallback_data(self, company_name: str, search_type: str) -> List[Dict[str, str]]:
        """Provides non-generic markers for the AI when search data is unavailable."""
        self.is_degraded = True
        fallbacks = {
            "overview": [
                {"title": f"Strategic Profile: {company_name}", "snippet": f"[INSUFFICIENT_SEARCH_DATA] Provide strategic analysis for {company_name} based on internal business intelligence only."}
            ],
            "pricing": [
                {"title": f"Pricing Architecture", "snippet": f"[INSUFFICIENT_SEARCH_DATA] Analyze likely pricing models for {company_name} based on industry standards."}
            ],
            "reviews": [
                {"title": f"Market Sentiment", "snippet": f"[INSUFFICIENT_SEARCH_DATA] Estimate market perception of {company_name} using competitive benchmarks."}
            ]
        }
        return fallbacks.get(search_type, [])


# Singleton instance
_search_service: Optional[SearchService] = None


def get_search_service() -> SearchService:
    """Get or create search service singleton."""
    global _search_service
    if _search_service is None:
        _search_service = SearchService()
    return _search_service
