"""Enhanced analysis service with advanced AI capabilities."""
import json
import logging
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from enum import Enum

from backend.services.search_service import get_search_service
from backend.services.ai_service import get_ai_service
from backend.cache import cache_result, get_cached_search_result

logger = logging.getLogger(__name__)


class AnalysisType(str, Enum):
    """Types of analysis."""
    STANDARD = "standard"
    DEEP_DIVE = "deep_dive"
    PRICING = "pricing"
    SENTIMENT = "sentiment"
    TRENDS = "trends"


@dataclass
class MarketGap:
    """Identified market gap."""
    description: str
    size: str  # tiny, small, medium, large, massive
    confidence: float  # 0-1
    competitors_weak: List[str]


@dataclass
class CompetitorWeakness:
    """Competitor weakness with evidence."""
    competitor: str
    weakness: str
    evidence: str
    source_url: Optional[str]
    confidence: float


@dataclass
class PricingStrategy:
    """Pricing strategy analysis."""
    model: str  # subscription, freemium, one-time, hybrid
    price_points: List[float]
    billing_cycles: List[str]
    comparison_to_avg: str  # above, below, at average


class EnhancedAnalysisService:
    """Advanced analysis service with AI-powered insights."""

    def __init__(self):
        """Initialize enhanced analysis service."""
        self.search_service = get_search_service()
        self.ai_service = get_ai_service()

    def analyze_with_predictions(
        self,
        company: str,
        competitors: List[str],
        months_ahead: int = 6,
    ) -> Dict[str, Any]:
        """Analyze and predict future market position.

        Args:
            company: Main company
            competitors: Competitor list
            months_ahead: How many months to predict

        Returns:
            Dict with predictions and confidence scores
        """
        # 1. Get current analysis
        current = self.analyze_competitors(company, competitors)

        # 2. Get historical data (if available)
        # (Will be implemented with DB)

        # 3. Use AI to predict trends
        prompt = f"""
        Based on this current competitive analysis for {company}:

        {json.dumps(current, indent=2)[:3000]}...

        Predict the market position of {company} in {months_ahead} months.

        Consider:
        - Current momentum of each competitor
        - Recent product launches or funding rounds
        - Market trends (if known)
        - Economic factors

        Return JSON:
        {{
          "predictions": {{
            "market_share_change": float,  # -100 to +100
            "threat_level_change": "increase" | "decrease" | "stable",
            "likely_actions": [
              {{"competitor": "...", "action": "...", "probability": 0.7}}
            ]
          }},
          "recommended_actions": [str],
          "confidence": float
        }}
        """

        response = self.ai_service.generate_response(
            prompt=prompt,
            system_prompt="You are a strategic foresight analyst. Predict market dynamics.",
            temperature=0.3,
            max_tokens=2048,
        )

        try:
            predictions = json.loads(response)
            return predictions
        except json.JSONDecodeError:
            return {"predictions": {}, "error": "Failed to parse predictions"}

    def benchmark_against_industry(
        self,
        company: str,
        industry: str,
        competitors: List[str],
    ) -> Dict[str, Any]:
        """Benchmark company against industry averages.

        Args:
            company: Company to benchmark
            industry: Industry name
            competitors: Competitor names

        Returns:
            Benchmark results with percentiles
        """
        # Get all companies' data
        all_companies = [company] + competitors
        company_data = {}

        for comp in all_companies:
            data = self.search_service.search_company(comp)
            company_data[comp] = data

        # Use AI to extract metrics and compare
        prompt = f"""
        Industry: {industry}

        Company data:
        {json.dumps(company_data, indent=2)[:4000]}

        Extract and compare these metrics across all companies:
        - Pricing range (min, max, average)
        - Years in market
        - Customer base size (estimate)
        - Feature count
        - Review scores

        Return JSON:
        {{
          "industry_averages": {{
            "avg_price_monthly": float,
            "avg_features": int,
            "avg_review_score": float
          }},
          "company_benchmarks": {{
            "{company}": {{
              "price_percentile": 0-100,
              "features_percentile": 0-100,
              "quality_percentile": 0-100,
              "overall_percentile": 0-100
            }}
          }},
          "gaps": [
            {{
              "metric": "...",
              "company": "...",
              "gap_vs_avg": "...",
              "opportunity": bool
            }}
          ]
        }}
        """

        response = self.ai_service.generate_response(
            prompt=prompt,
            system_prompt="You are a business intelligence analyst. Extract metrics and calculate percentiles.",
            temperature=0.2,
            max_tokens=3000,
        )

        try:
            return json.loads(response)
        except json.JSONDecodeError:
            return {"benchmarks": {}, "error": "Failed to parse"}

    def track_changes_over_time(
        self,
        company: str,
        days_back: int = 30,
    ) -> Dict[str, Any]:
        """Track how competitor analysis has changed over time.

        Args:
            company: Company to track
            days_back: How many days to look back

        Returns:
            Dict with changes detected
        """
        # This would query historical analyses from database
        # For now, placeholder
        return {
            "company": company,
            "changes_detected": 0,
            "note": "Historical tracking requires database implementation",
        }

    def extract_pricing_strategies(
        self,
        company: str,
        competitors: List[str],
    ) -> List[Dict[str, Any]]:
        """Extract detailed pricing strategies using NLP.

        Args:
            company: Main company
            competitors: Competitors to analyze

        Returns:
            List of pricing strategy dicts
        """
        # Search for pricing info
        companies = [company] + competitors
        strategies = []

        for comp in companies:
            data = self.search_service.search_company(comp)
            pricing_text = data.get("pricing", "")

            if not pricing_text:
                continue

            prompt = f"""
            Extract pricing strategy from this text:
            {pricing_text[:2000]}

            Return JSON:
            {{
              "company": "{comp}",
              "model": "subscription" | "freemium" | "one_time" | "hybrid",
              "price_points": [float],
              "billing_cycles": ["monthly", "annual"],
              "free_trial_days": int | null,
              "money_back_guarantee": bool,
              "pricing_page_url": str | null
            }}
            """

            response = self.ai_service.generate_response(
                prompt=prompt,
                system_prompt="You are a pricing strategist. Extract structured pricing data.",
                temperature=0.2,
                max_tokens=512,
            )

            try:
                strategy = json.loads(response)
                strategies.append(strategy)
            except json.JSONDecodeError:
                continue

        return strategies

    def monitor_news_alerts(
        self,
        company: str,
        competitors: List[str],
        lookback_days: int = 1,
    ) -> List[Dict[str, Any]]:
        """Monitor recent news for alerts.

        Args:
            company: Company to monitor
            competitors: Competitors to monitor
            lookback_days: Days to look back

        Returns:
            List of news alerts with sentiment
        """
        try:
            from newsapi import NewsApiClient
            from backend.config import Config

            newsapi = NewsApiClient(api_key=Config.NEWSAPI_KEY)
            all_articles = []

            for comp in [company] + competitors:
                try:
                    articles = newsapi.get_everything(
                        q=comp,
                        from_param=(datetime.utcnow() - timedelta(days=lookback_days)).strftime("%Y-%m-%d"),
                        to=datetime.utcnow().strftime("%Y-%m-%d"),
                        language="en",
                        sort_by="relevancy",
                        page_size=10,
                    )
                    all_articles.extend(articles.get("articles", []))
                except Exception as e:
                    logger.warning(f"NewsAPI error for {comp}: {e}")

            # Sentiment analysis with AI
            alerts = []
            for article in all_articles[:20]:
                sentiment = self._analyze_sentiment(article["title"] + " " + (article["description"] or ""))

                if sentiment["score"] < -0.3:  # Negative news
                    alerts.append({
                        "title": article["title"],
                        "url": article["url"],
                        "source": article["source"]["name"],
                        "published_at": article["publishedAt"],
                        "sentiment": sentiment,
                        "companies_mentioned": [company] + competitors,  # TODO: NER
                    })

            return alerts

        except ImportError:
            logger.warning("NewsAPI not installed, skipping news monitoring")
            return []

    def _analyze_sentiment(self, text: str) -> Dict[str, Any]:
        """Analyze sentiment of text using AI."""
        prompt = f"""Analyze sentiment of this text. Return JSON:
        {{
          "sentiment": "positive" | "neutral" | "negative",
          "score": float,  # -1 to +1
          "explanation": str
        }}

        Text: {text[:500]}
        """

        try:
            response = self.ai_service.generate_response(
                prompt=prompt,
                system_prompt="You are a sentiment analysis expert.",
                temperature=0.3,
                max_tokens=200,
            )
            return json.loads(response)
        except:
            return {"sentiment": "neutral", "score": 0.0, "explanation": "Error"}

    def generate_competitive_matrix(
        self,
        companies: List[str],
        dimensions: List[str] = None,
    ) -> Dict[str, Any]:
        """Generate 2D competitive positioning matrix.

        Args:
            companies: List of companies to compare
            dimensions: Custom dimensions (default: price vs quality)

        Returns:
            Matrix data for visualization
        """
        if dimensions is None:
            dimensions = ["Price", "Quality", "Features", "Support"]

        # Gather data
        company_data = {}
        for comp in companies:
            data = self.search_service.search_company(comp)
            company_data[comp] = data

        # AI extraction of scores
        prompt = f"""
        For these companies, score each on 1-10 scale:

        {json.dumps({k: {"overview": v.get("overview", "")[:500], "pricing": v.get("pricing", "")[:500]} for k, v in company_data.items()}, indent=2)}

        Dimensions: {dimensions}

        Return JSON:
        {{
          "matrix": {{
            "companies": [
              {{
                "name": "...",
                "scores": {{"Price": float, "Quality": float, ...}}
              }}
            ]
          }},
          "insights": [str]
        }}
        """

        response = self.ai_service.generate_response(
            prompt=prompt,
            system_prompt="You are a business analyst scoring companies on various dimensions.",
            temperature=0.3,
            max_tokens=1000,
        )

        try:
            return json.loads(response)
        except:
            return {"matrix": {"companies": []}, "error": "Failed to generate matrix"}

    def generate_executive_summary(
        self,
        analysis: Dict[str, Any],
        max_length: int = 500,
    ) -> str:
        """Generate concise executive summary.

        Args:
            analysis: Full analysis dict
            max_length: Max characters

        Returns:
            Exec summary string
        """
        prompt = f"""
        Create a concise executive summary (max {max_length} chars) from this analysis:

        {json.dumps(analysis, indent=2)[:3000]}

        Focus on:
        - Key competitive threats
        - Top 3 opportunities
        - Critical action items

        Be direct, data-driven, executive tone.
        """

        summary = self.ai_service.generate_response(
            prompt=prompt,
            system_prompt="You are a CEO's executive assistant. Write clear, concise summaries.",
            temperature=0.4,
            max_tokens=500,
        )

        return summary[:max_length]

    def export_to_multiple_formats(
        self,
        analysis: Dict[str, Any],
        formats: List[str] = None,
    ) -> Dict[str, bytes]:
        """Export analysis to multiple formats.

        Args:
            analysis: Analysis data
            formats: List of formats: 'pdf', 'json', 'csv', 'md'

        Returns:
            Dict mapping format -> file bytes
        """
        if formats is None:
            formats = ["pdf", "json", "md"]

        exports = {}

        for fmt in formats:
            try:
                if fmt == "pdf":
                    from weasyprint import HTML, CSS
                    import jinja2

                    # Render HTML template (simplified)
                    html_content = f"<h1>Competitive Analysis</h1><pre>{json.dumps(analysis, indent=2)}</pre>"
                    pdf_bytes = HTML(string=html_content).write_pdf()
                    exports["pdf"] = pdf_bytes

                elif fmt == "json":
                    json_bytes = json.dumps(analysis, indent=2).encode("utf-8")
                    exports["json"] = json_bytes

                elif fmt == "md":
                    md_content = self._to_markdown(analysis)
                    exports["md"] = md_content.encode("utf-8")

                elif fmt == "csv":
                    csv_content = self._to_csv(analysis)
                    exports["csv"] = csv_content.encode("utf-8")

            except Exception as e:
                logger.error(f"Export to {fmt} failed: {e}")

        return exports

    def _to_markdown(self, analysis: Dict[str, Any]) -> str:
        """Convert analysis to Markdown format."""
        md = "# Competitive Analysis Report\n\n"
        md += f"**Company:** {analysis.get('company', 'N/A')}\n\n"

        if "company_overview" in analysis:
            md += "## Company Overview\n\n"
            md += f"**Summary:** {analysis['company_overview'].get('summary', 'N/A')}\n\n"

            strengths = analysis['company_overview'].get('strengths', [])
            if strengths:
                md += "### Strengths\n" + "\n".join([f"- {s}" for s in strengths]) + "\n\n"

            weaknesses = analysis['company_overview'].get('weaknesses', [])
            if weaknesses:
                md += "### Weaknesses\n" + "\n".join([f"- {w}" for w in weaknesses]) + "\n\n"

        if "competitors" in analysis:
            md += "## Competitors\n\n"
            for comp in analysis["competitors"]:
                md += f"### {comp.get('name', 'Unknown')}\n"
                md += f"**Threat Level:** {comp.get('threat_level', 'medium')}\n"
                md += f"**Summary:** {comp.get('summary', 'N/A')}\n\n"

        if "swot" in analysis:
            swot = analysis["swot"]
            md += "## SWOT Analysis\n\n"
            for quadrant in ["strengths", "weaknesses", "opportunities", "threats"]:
                items = swot.get(quadrant, [])
                if items:
                    md += f"### {quadrant.title()}\n" + "\n".join([f"- {item}" for item in items]) + "\n\n"

        return md

    def _to_csv(self, analysis: Dict[str, Any]) -> str:
        """Convert analysis to CSV format."""
        import csv
        import io

        output = io.StringIO()
        writer = csv.writer(output)

        # Competitors sheet
        writer.writerow(["Competitors"])
        writer.writerow(["Name", "Threat Level", "Summary", "Market Position"])
        for comp in analysis.get("competitors", []):
            writer.writerow([
                comp.get("name", ""),
                comp.get("threat_level", ""),
                comp.get("summary", "")[:200],
                comp.get("market_position", ""),
            ])

        output.write("\n\n")

        # SWOT sheet
        writer.writerow(["SWOT"])
        writer.writerow(["Quadrant", "Item"])
        for quadrant in ["strengths", "weaknesses", "opportunities", "threats"]:
            for item in analysis.get("swot", {}).get(quadrant, []):
                writer.writerow([quadrant.title(), item])

        return output.getvalue()
