"""
Enhanced analysis service tests.
"""
import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime, timedelta

from backend.services.enhanced_analysis import (
    EnhancedAnalysisService,
    MarketGap,
    PricingStrategy
)


class TestEnhancedAnalysis:
    """Tests for enhanced analysis service."""
    
    @pytest.fixture
    def service(self):
        """Create enhanced analysis service."""
        with patch('backend.services.enhanced_search.get_multi_search_service') as mock_search, \
             patch('backend.services.enhanced_analysis.get_ai_service') as mock_ai:
            mock_search.return_value = MagicMock()
            mock_ai.return_value = MagicMock()
            return EnhancedAnalysisService()
    
    def test_analyze_with_predictions(self, service):
        """Test predictive analysis."""
        service.analyze_competitors = MagicMock(return_value={
            "company_overview": {"name": "TestCo"}
        })
        service.ai_service.generate_response = MagicMock(return_value='{"predictions": {}}')
        
        result = service.analyze_with_predictions("TestCo", ["Comp1"], months_ahead=6)
        
        assert "predictions" in result
    
    def test_benchmark_against_industry(self, service):
        """Test industry benchmarking."""
        service.search_service.search_company = MagicMock(return_value={
            "overview": "Company data"
        })
        service.ai_service.generate_response = MagicMock(return_value='{"benchmarks": {}}')
        
        result = service.benchmark_against_industry(
            "TestCo", 
            "Technology", 
            ["Comp1"]
        )
        
        assert "benchmarks" in result
    
    def test_track_changes_over_time(self, service):
        """Test historical tracking."""
        result = service.track_changes_over_time("TestCo", days_back=30)
        assert result["company"] == "TestCo"
    
    def test_extract_pricing_strategies(self, service):
        """Test pricing extraction."""
        service.search_service.search_company = MagicMock(return_value={
            "pricing": "Basic plan: $29/month"
        })
        service.ai_service.generate_response = MagicMock(
            return_value='{"model": "subscription", "price_points": [29.0]}'
        )
        
        strategies = service.extract_pricing_strategies("TestCo", ["Comp1"])
        
        assert len(strategies) > 0
        assert "model" in strategies[0]
    
    def test_export_to_multiple_formats(self, service):
        """Test export functionality."""
        analysis = {
            "company_overview": {
                "name": "TestCo",
                "summary": "A test company",
                "strengths": ["Innovation"],
                "weaknesses": ["Market share"]
            },
            "competitors": [
                {"name": "Comp1", "threat_level": "medium"}
            ]
        }
        
        exports = service.export_to_multiple_formats(
            analysis, 
            formats=["json", "md"]
        )
        
        assert "json" in exports
        assert "md" in exports
        assert isinstance(exports["json"], bytes)
        assert isinstance(exports["md"], bytes)
    
    def test_generate_executive_summary(self, service):
        """Test executive summary generation."""
        analysis = {
            "company_overview": {"name": "TestCo"},
            "competitors": [{"name": "Comp1", "threat_level": "high"}],
            "swot": {
                "strengths": ["Strong brand"],
                "weaknesses": ["High costs"],
                "opportunities": ["New markets"],
                "threats": ["New entrants"]
            }
        }
        
        service.ai_service.generate_response = MagicMock(
            return_value="Concise executive summary."
        )
        
        summary = service.generate_executive_summary(analysis, max_length=100)
        
        assert isinstance(summary, str)
        assert len(summary) <= 100
