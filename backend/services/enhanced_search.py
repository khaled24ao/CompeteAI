"""Multi-source search service with NewsAPI, Reddit, Trustpilot integration."""
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from dataclasses import dataclass
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """Normalized search result from any source."""
    title: str
    snippet: str
    url: str
    source: str
    published_at: Optional[datetime] = None
    author: Optional[str] = None
    score: float = 0.5
    metadata: Optional[Dict[str, Any]] = None


class SearchSource(ABC):
    """Abstract base class for search sources."""
    
    @abstractmethod
    def search(self, query: str, limit: int = 10) -> List[SearchResult]:
        """Search this source."""
        pass
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Source name."""
        pass


class DuckDuckGoSource(SearchSource):
    """DuckDuckGo search wrapper."""
    
    def __init__(self):
        from backend.services.search_service import get_search_service
        self._search_service = get_search_service()
    
    def search(self, query: str, limit: int = 10) -> List[SearchResult]:
        raw_results = self._search_service.search(query, max_results=limit)
        return [
            SearchResult(
                title=r.get("title", ""),
                snippet=r.get("snippet", ""),
                url=r.get("url", ""),
                source="duckduckgo",
                score=0.7
            ) for r in raw_results if r.get("url")
        ]
    
    @property
    def name(self) -> str:
        return "duckduckgo"


class NewsAPISource(SearchSource):
    """NewsAPI search for news articles."""
    
    def __init__(self):
        from newsapi import NewsApiClient
        from backend.config import Config
        
        if not Config.NEWSAPI_KEY:
            raise ValueError("NEWSAPI_KEY not configured")
        self.client = NewsApiClient(api_key=Config.NEWSAPI_KEY)
    
    def search(self, query: str, limit: int = 10) -> List[SearchResult]:
        try:
            response = self.client.get_everything(
                q=query,
                language="en",
                sort_by="relevancy",
                page_size=min(limit, 100)
            )
            
            results = []
            for article in response.get("articles", [])[:limit]:
                pub_date = None
                if article.get("publishedAt"):
                    try:
                        pub_date = datetime.strptime(
                            article["publishedAt"], 
                            "%Y-%m-%dT%H:%M:%SZ"
                        )
                    except ValueError:
                        pass
                
                results.append(SearchResult(
                    title=article.get("title", ""),
                    snippet=article.get("description", "") or article.get("content", ""),
                    url=article.get("url", ""),
                    source="newsapi",
                    published_at=pub_date,
                    author=article.get("source", {}).get("name"),
                    score=0.9
                ))
            
            return results
        except Exception as e:
            logger.error(f"NewsAPI search failed for '{query}': {e}")
            return []
    
    @property
    def name(self) -> str:
        return "newsapi"


class RedditSource(SearchSource):
    """Reddit search using PRAW."""
    
    def __init__(self):
        import praw
        from backend.config import Config
        
        if not all([Config.REDDIT_CLIENT_ID, Config.REDDIT_CLIENT_SECRET]):
            raise ValueError("Reddit credentials not configured")
        
        self.reddit = praw.Reddit(
            client_id=Config.REDDIT_CLIENT_ID,
            client_secret=Config.REDDIT_CLIENT_SECRET,
            user_agent="CompeteAI/1.0"
        )
    
    def search(self, query: str, limit: int = 10) -> List[SearchResult]:
        try:
            results = []
            subreddit = self.reddit.subreddit("all")
            
            for submission in subreddit.search(query, limit=limit, sort="relevance"):
                results.append(SearchResult(
                    title=submission.title,
                    snippet=submission.selftext[:500] if hasattr(submission, 'selftext') and submission.selftext else "",
                    url=f"https://reddit.com{submission.permalink}",
                    source="reddit",
                    published_at=datetime.fromtimestamp(submission.created_utc),
                    author=str(submission.author) if submission.author else None,
                    score=min(submission.score / 100.0, 1.0),
                    metadata={
                        "score": submission.score,
                        "num_comments": submission.num_comments,
                        "subreddit": str(submission.subreddit)
                    }
                ))
            
            return results
        except Exception as e:
            logger.error(f"Reddit search failed for '{query}': {e}")
            return []
    
    @property
    def name(self) -> str:
        return "reddit"


class TrustpilotSource(SearchSource):
    """Trustpilot reviews search (using site-specific DuckDuckGo)."""
    
    def __init__(self):
        from duckduckgo_search import DDGS
        self.ddgs = DDGS()
    
    def search(self, query: str, limit: int = 10) -> List[SearchResult]:
        try:
            search_query = f"site:trustpilot.com {query}"
            results = []
            
            for result in self.ddgs.text(search_query, max_results=limit):
                results.append(SearchResult(
                    title=result.get("title", ""),
                    snippet=result.get("body", ""),
                    url=result.get("href", ""),
                    source="trustpilot",
                    score=0.8,
                    metadata={"site": "trustpilot"}
                ))
            
            return results
        except Exception as e:
            logger.error(f"Trustpilot search failed for '{query}': {e}")
            return []
    
    @property
    def name(self) -> str:
        return "trustpilot"


class MultiSourceSearchService:
    """Orchestrates searches across multiple sources."""
    
    def __init__(self):
        self.sources: Dict[str, SearchSource] = {}
        self._init_sources()
    
    def _init_sources(self):
        """Initialize available search sources."""
        # Always available
        self.sources["duckduckgo"] = DuckDuckGoSource()
        
        # Conditional on API keys
        if Config.NEWSAPI_KEY:
            try:
                self.sources["newsapi"] = NewsAPISource()
                logger.info("NewsAPI source initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize NewsAPI: {e}")
        
        if Config.REDDIT_CLIENT_ID and Config.REDDIT_CLIENT_SECRET:
            try:
                self.sources["reddit"] = RedditSource()
                logger.info("Reddit source initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize Reddit: {e}")
        
        # Trustpilot (always available via DDG)
        self.sources["trustpilot"] = TrustpilotSource()
        
        logger.info(f"Initialized {len(self.sources)} search sources")
    
    def search(
        self,
        query: str,
        sources: Optional[List[str]] = None,
        limit_per_source: int = 5,
        deduplicate: bool = True
    ) -> Dict[str, List[SearchResult]]:
        """Search across multiple sources."""
        results = {}
        seen_urls = set()
        
        source_list = sources or list(self.sources.keys())
        
        for source_name in source_list:
            if source_name not in self.sources:
                logger.warning(f"Source '{source_name}' not available")
                continue
            
            try:
                source = self.sources[source_name]
                source_results = source.search(query, limit=limit_per_source)
                
                if deduplicate:
                    unique = []
                    for r in source_results:
                        if r.url and r.url not in seen_urls:
                            seen_urls.add(r.url)
                            unique.append(r)
                    results[source_name] = unique
                else:
                    results[source_name] = source_results
                    
                logger.info(f"Got {len(results[source_name])} results from {source_name}")
                
            except Exception as e:
                logger.error(f"Error searching {source_name}: {e}")
                results[source_name] = []
        
        return results
    
    def search_company(
        self,
        company: str,
        include_sources: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Comprehensive company search across all sources."""
        combined = {
            "overview": [],
            "pricing": [],
            "reviews": [],
            "news": [],
            "social": [],
            "trustpilot": []
        }
        
        search_queries = {
            "overview": [f"{company} overview products services features"],
            "pricing": [f"{company} pricing plans cost", f"{company} pricing model"],
            "reviews": [f"{company} reviews complaints", f"{company} customer feedback"],
            "news": [f"{company} news updates 2024"],
            "social": [f"{company} discussion forum community"],
        }
        
        for category, queries in search_queries.items():
            all_results = []
            
            for query in queries:
                try:
                    search_results = self.search(
                        query=query,
                        sources=include_sources,
                        limit_per_source=3
                    )
                    
                    for source_results in search_results.values():
                        for r in source_results:
                            all_results.append({
                                "title": r.title,
                                "snippet": r.snippet,
                                "url": r.url,
                                "source": r.source,
                                "published_at": r.published_at.isoformat() if r.published_at else None,
                                "score": r.score
                            })
                except Exception as e:
                    logger.error(f"Failed {category} search: {e}")
            
            # Deduplicate by URL and sort by score
            seen = set()
            unique = []
            for r in sorted(all_results, key=lambda x: x.get("score", 0), reverse=True):
                if r["url"] and r["url"] not in seen:
                    seen.add(r["url"])
                    unique.append(r)
            
            combined[category] = unique[:10]  # Keep top 10 per category
        
        # Dedicated Trustpilot search
        try:
            trustpilot_results = self.search(
                query=f"{company} reviews",
                sources=["trustpilot"],
                limit_per_source=5
            )
            combined["trustpilot"] = [
                {
                    "title": r.title,
                    "snippet": r.snippet,
                    "url": r.url,
                    "source": r.source,
                    "score": r.score,
                    "metadata": r.metadata
                }
                for r in trustpilot_results.get("trustpilot", [])
            ]
        except Exception as e:
            logger.error(f"Trustpilot search failed: {e}")
        
        return combined
    
    def get_available_sources(self) -> List[str]:
        """Get list of available search sources."""
        return list(self.sources.keys())
    
    def get_source_stats(self) -> Dict[str, Any]:
        """Get statistics about source availability."""
        return {
            "available_sources": list(self.sources.keys()),
            "total_sources": len(self.sources),
        }


# Singleton
_multi_search_service: Optional[MultiSourceSearchService] = None


def get_multi_search_service() -> MultiSourceSearchService:
    """Get or create multi-source search service."""
    global _multi_search_service
    if _multi_search_service is None:
        _multi_search_service = MultiSourceSearchService()
    return _multi_search_service  # Return top 20
