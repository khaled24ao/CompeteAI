"""
Tests for multi-source search service.
"""
import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime

from backend.services.enhanced_search import (
    MultiSourceSearchService,
    SearchResult,
    DuckDuckGoSource,
    NewsAPISource,
    RedditSource,
    TrustpilotSource
)


class TestMultiSourceSearch:
    """Tests for multi-source search."""
    
    def test_initialization(self):
        """Test service initializes with available sources."""
        service = MultiSourceSearchService()
        sources = service.get_available_sources()
        
        assert "duckduckgo" in sources
        assert isinstance(service.sources["duckduckgo"], DuckDuckGoSource)
    
    def test_search_duckduckgo(self):
        """Test DuckDuckGo search."""
        service = MultiSourceSearchService()
        results = service.search("test query", sources=["duckduckgo"], limit_per_source=3)
        
        assert "duckduckgo" in results
        assert isinstance(results["duckduckgo"], list)
    
    def test_search_with_deduplication(self):
        """Test result deduplication."""
        service = MultiSourceSearchService()
        results = service.search(
            "python programming", 
            deduplicate=True,
            limit_per_source=5
        )
        
        # Check no duplicate URLs within each source
        for source_name, source_results in results.items():
            urls = [r.url for r in source_results if r.url]
            assert len(urls) == len(set(urls)), f"Duplicates in {source_name}"
    
    @patch('backend.services.enhanced_search.Config')
    def test_search_newsapi_with_key(self, mock_config):
        """Test NewsAPI when key is configured."""
        mock_config.NEWSAPI_KEY = "test-key"
        
        with patch('backend.services.enhanced_search.NewsAPISource') as mock_news:
            mock_instance = MagicMock()
            mock_instance.search.return_value = [
                SearchResult(
                    title="Test News",
                    snippet="Test snippet",
                    url="https://example.com",
                    source="newsapi",
                    score=0.9
                )
            ]
            mock_news.return_value = mock_instance
            
            service = MultiSourceSearchService()
            assert "newsapi" in service.sources
    
    def test_search_company_comprehensive(self):
        """Test comprehensive company search."""
        service = MultiSourceSearchService()
        
        # Mock individual searches
        with patch.object(service, 'search') as mock_search:
            mock_search.return_value = {
                "duckduckgo": [
                    SearchResult("Title", "Snippet", "http://test.com", "duckduckgo", 0.7)
                ]
            }
            
            result = service.search_company("Apple Inc")
            
            assert "overview" in result
            assert "pricing" in result
            assert "reviews" in result
            assert "news" in result
            assert isinstance(result["overview"], list)


class TestSearchSources:
    """Tests for individual search sources."""
    
    def test_duckduckgo_source(self):
        """Test DuckDuckGo source."""
        source = DuckDuckGoSource()
        assert source.name == "duckduckgo"
        
        # Search (uses real DDG - might be flaky in tests)
        # results = source.search("python", limit=2)
        # assert len(results) <= 2
        # for r in results:
        #     assert r.source == "duckduckgo"
    
    def test_trustpilot_source(self):
        """Test Trustpilot source (site-specific search)."""
        source = TrustpilotSource()
        assert source.name == "trustpilot"
        
        # This uses DDG with site: filter
        # results = source.search("acme", limit=2)
        # assert len(results) <= 2


class TestSearchResult:
    """Tests for SearchResult dataclass."""
    
    def test_create_search_result(self):
        """Test SearchResult creation."""
        result = SearchResult(
            title="Test",
            snippet="Test snippet",
            url="https://test.com",
            source="duckduckgo",
            score=0.8,
            published_at=datetime.utcnow()
        )
        
        assert result.title == "Test"
        assert result.source == "duckduckgo"
        assert 0 <= result.score <= 1.0
