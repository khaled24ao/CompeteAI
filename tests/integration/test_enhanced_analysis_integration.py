"""
Test suite for Enhance service integration.
"""
import pytest
from unittest.mock import patch, MagicMock
from datetime import datetime

from backend.services.enhanced_analysis import EnhancedAnalysisService


class TestEnhancedAnalysisIntegration:
    """Integration-style tests for enhanced analysis."""
    
    @pytest.fixture
    def service(self):
        """Create real service instance (no mocking)."""
        # This will use real implementations where possible
        return EnhancedAnalysisService()
    
    @patch('backend.services.search_service.DDGS')
    def test_analyze_with_predictions_flow(self, mock_ddgs, service):
        """Test full prediction workflow."""
        # Mock DDG
        mock_ddgs.return_value.__enter__.return_value.text.return_value = [
            {"title": "Apple Inc", "body": "Technology company", "href": "https://apple.com"}
        ]
        
        # Mock AI
        service.ai_service.generate_response = MagicMock(
            return_value='{"predictions": {"market_share_change": 5.2}}'
        )
        
        result = service.analyze_with_predictions("Apple", ["Google"], months_ahead=12)
        
        assert "predictions" in result
    
    def test_benchmark_against_industry_flow(self, service):
        """Test benchmarking against industry."""
        service.search_service.search_company = MagicMock(return_value={
            "overview": "Leading tech company",
            "pricing": "$9.99/month"
        })
        
        service.ai_service.generate_response = MagicMock(return_value='''
        {
            "industry_averages": {"avg_price_monthly": 12.99},
            "company_benchmarks": {"Apple": {"price_percentile": 60}},
            "gaps": []
        }
        ''')
        
        result = service.benchmark_against_industry("Apple", "Tech", ["Samsung"])
        
        assert "industry_averages" in result
    
    def test_pricing_extraction_flow(self, service):
        """Test pricing strategy extraction."""
        service.search_service.search_company = MagicMock(return_value={
            "pricing": "Premium plan at $29.99/month, annual billing available. 14-day free trial."
        })
        
        service.ai_service.generate_response = MagicMock(
            return_value='''
            {
                "company": "Apple",
                "model": "subscription",
                "price_points": [29.99],
                "billing_cycles": ["monthly", "annual"],
                "free_trial_days": 14
            }
            '''
        )
        
        strategies = service.extract_pricing_strategies("Apple", ["Samsung"])
        
        assert len(strategies) >= 1
        assert strategies[0].get("model") == "subscription"
    
    def test_export_all_formats(self, service):
        """Test export to all formats."""
        analysis = {
            "company_overview": {
                "name": "TestCo",
                "summary": "A company",
                "strengths": ["A", "B"],
                "weaknesses": ["C"]
            },
            "competitors": [
                {"name": "Comp1", "threat_level": "high", "summary": "Competitor"}
            ],
            "swot": {"strengths": [], "weaknesses": [], "opportunities": [], "threats": []}
        }
        
        exports = service.export_to_multiple_formats(
            analysis,
            formats=["json", "md", "csv", "pdf"]
        )
        
        assert "json" in exports
        assert "md" in exports
        assert "csv" in exports
        assert "pdf" in exports
        assert isinstance(exports["json"], bytes)
