"""Analysis Service for competitor analysis in CompeteAI."""
import json
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime

from backend.services.search_service import get_search_service
from backend.services.ai_service import get_ai_service, AIServiceError

logger = logging.getLogger(__name__)

# Minimum data threshold - if less than this, use knowledge-based mode
MIN_DATA_CHARS = 50


class AnalysisServiceError(Exception):
    """Custom exception for analysis service errors."""
    pass


class AnalysisService:
    """Service for processing and analyzing competitor data."""

    def __init__(self):
        """Initialize analysis service."""
        logger.info("AnalysisService initialized")

    def process_search_results(
        self,
        search_results: List[Dict[str, str]],
    ) -> List[Dict[str, Any]]:
        """Process raw search results into structured competitor data.

        Args:
            search_results: Raw search results from SearchService

        Returns:
            Processed competitor data with extracted entities
        """
        try:
            processed = []

            for result in search_results:
                processed.append({
                    "title": result.get("title", ""),
                    "snippet": result.get("snippet", ""),
                    "url": result.get("url", ""),
                    "source": self._extract_domain(result.get("url", "")),
                    "relevance_score": self._calculate_relevance(result),
                })

            # Sort by relevance
            processed.sort(key=lambda x: x["relevance_score"], reverse=True)

            logger.info(f"Processed {len(processed)} search results")
            return processed

        except Exception as e:
            logger.error(f"Error processing search results: {e}", exc_info=True)
            raise AnalysisServiceError(f"Processing failed: {str(e)}")

    def extract_competitor_names(
        self,
        business_name: str,
        industry: str,
        processed_results: List[Dict[str, Any]],
    ) -> List[str]:
        """Extract potential competitor names from processed results.

        Args:
            business_name: Name of the business being analyzed
            industry: Industry sector
            processed_results: Processed search results

        Returns:
            List of potential competitor names
        """
        competitors = set()

        # Business name words to exclude
        business_words = set(business_name.lower().split())

        for result in processed_results[:20]:  # Check top 20 results
            title = result.get("title", "")
            snippet = result.get("snippet", "")

            # Simple extraction: look for capitalized phrases in title
            # This is a skeleton implementation
            words = title.split()
            for i, word in enumerate(words):
                if word[0].isupper() and len(word) > 2:
                    # Check if it's not the business name
                    if word.lower() not in business_words:
                        competitors.add(word)

        logger.info(f"Extracted {len(competitors)} potential competitor names")
        return list(competitors)[:15]  # Limit to 15

    def identify_market_gaps(
        self,
        business_description: str,
        competitor_data: List[Dict[str, Any]],
    ) -> List[str]:
        """Identify potential market gaps based on competitor analysis.

        Args:
            business_description: Description of the business
            competitor_data: List of competitor data

        Returns:
            List of identified market gaps
        """
        gaps = []

        # Skeleton implementation
        # Placeholder for actual gap identification logic
        if len(competitor_data) < 3:
            gaps.append("Low competition in market - opportunity for entry")
        else:
            gaps.append("Market appears saturated - differentiation needed")

        logger.info(f"Identified {len(gaps)} market gaps")
        return gaps

    def calculate_competitive_score(
        self,
        business_name: str,
        industry: str,
        competitor_count: int,
        search_volume: int,
    ) -> Dict[str, Any]:
        """Calculate a competitive intensity score.

        Args:
            business_name: Business name
            industry: Industry sector
            competitor_count: Number of competitors identified
            search_volume: Estimated search volume (placeholder)

        Returns:
            Dictionary with score and assessment
        """
        # Simple scoring algorithm (skeleton)
        if competitor_count == 0:
            score = 10  # No competition = high opportunity
            level = "Low"
        elif competitor_count < 5:
            score = 7
            level = "Medium-Low"
        elif competitor_count < 15:
            score = 5
            level = "Medium"
        elif competitor_count < 30:
            score = 3
            level = "High"
        else:
            score = 1
            level = "Very High"

        result = {
            "score": score,
            "level": level,
            "competitor_count": competitor_count,
            "industry": industry,
            "business": business_name,
            "timestamp": datetime.utcnow().isoformat(),
        }

        logger.info(f"Competitive score for {business_name}: {score}/10 ({level})")
        return result

    def generate_strategic_recommendations(
        self,
        business_description: str,
        competitor_analysis: Dict[str, Any],
        market_gaps: List[str],
    ) -> List[Dict[str, str]]:
        """Generate strategic recommendations.

        Args:
            business_description: Business description
            competitor_analysis: AI-generated competitor analysis
            market_gaps: Identified market gaps

        Returns:
            List of recommendation dictionaries with 'priority', 'action', 'rationale'
        """
        recommendations = []

        # Skeleton recommendations based on gaps
        for gap in market_gaps:
            recommendations.append({
                "priority": "Medium",
                "action": f"Exploit gap: {gap}",
                "rationale": "Market analysis indicates opportunity",
            })

        logger.info(f"Generated {len(recommendations)} strategic recommendations")
        return recommendations

    def analyze_competitors(
        self,
        company: str,
        competitors: List[str],
    ) -> Dict[str, Any]:
        """Comprehensive competitor analysis using search and AI.

        For each competitor and the main company, calls search_service.search_company()
        to gather overview, pricing, and reviews data. Then constructs a detailed
        prompt with all research data and sends to Groq AI for analysis.

        Args:
            company: Name of the main company
            competitors: List of competitor company names

        Returns:
            Dictionary containing structured analysis with keys:
                company_overview: {name, summary, strengths, weaknesses}
                competitors: [{name, summary, strengths, weaknesses, market_position, threat_level}]
                market_opportunities: []
                market_threats: []
                recommended_strategy: str
                quick_wins: []
                swot: {strengths, weaknesses, opportunities, threats}

        Raises:
            AnalysisServiceError: If analysis fails at any step
        """
        try:
            logger.info(f"Starting competitor analysis for '{company}' with {len(competitors)} competitors")

            # Step 1: Search main company
            search_service = get_search_service()
            try:
                main_company_data = search_service.search_company(company)
                logger.info(f"Retrieved main company data for '{company}': overview={len(main_company_data.get('overview', ''))} chars")
            except Exception as e:
                logger.error(f"Failed to search main company '{company}': {e}")
                main_company_data = {"overview": "", "pricing": "", "reviews": ""}

            # Step 2: Search each competitor
            competitor_data: Dict[str, Dict[str, str]] = {}
            for competitor in competitors:
                try:
                    data = search_service.search_company(competitor)
                    competitor_data[competitor] = data
                    logger.debug(f"Retrieved data for competitor '{competitor}': overview={len(data.get('overview', ''))} chars")
                except Exception as e:
                    logger.warning(f"Failed to search competitor '{competitor}': {e}")
                    competitor_data[competitor] = {"overview": "", "pricing": "", "reviews": ""}

            # Step 2.5: Check data quality and determine analysis mode
            total_data_chars = sum(
                len(v) for data in [main_company_data] + list(competitor_data.values()) 
                for v in data.values()
            )
            
            has_weak_data = total_data_chars < MIN_DATA_CHARS
            if has_weak_data:
                logger.warning(f"Data quality LOW: only {total_data_chars} chars. Using knowledge-based mode.")

            # Step 3: Build research data string
            research_parts = []
            research_parts.append(f"{'='*60}\n")
            research_parts.append(f"MAIN COMPANY: {company}\n")
            research_parts.append(f"{'='*60}\n")
            if any(main_company_data.values()):
                if main_company_data.get("overview"):
                    research_parts.append(f"[OVERVIEW]\n{main_company_data['overview']}\n\n")
                if main_company_data.get("pricing"):
                    research_parts.append(f"[PRICING]\n{main_company_data['pricing']}\n\n")
                if main_company_data.get("reviews"):
                    research_parts.append(f"[REVIEWS/COMPLAINTS]\n{main_company_data['reviews']}\n\n")
            else:
                research_parts.append("No data found.\n\n")

            research_parts.append(f"\n{'='*60}\n")
            research_parts.append("COMPETITORS\n")
            research_parts.append(f"{'='*60}\n\n")

            for comp_name, comp_data in competitor_data.items():
                research_parts.append(f"{'-'*40}\n")
                research_parts.append(f"COMPETITOR: {comp_name}\n")
                research_parts.append(f"{'-'*40}\n")
                if any(comp_data.values()):
                    if comp_data.get("overview"):
                        research_parts.append(f"[OVERVIEW]\n{comp_data['overview']}\n\n")
                    if comp_data.get("pricing"):
                        research_parts.append(f"[PRICING]\n{comp_data['pricing']}\n\n")
                    if comp_data.get("reviews"):
                        research_parts.append(f"[REVIEWS/COMPLAINTS]\n{comp_data['reviews']}\n\n")
                else:
                    research_parts.append("No data found.\n\n")

            research_data = "".join(research_parts)

            # Truncate if necessary (keep under 12000 chars to fit in context)
            if len(research_data) > 12000:
                logger.warning(f"Research data too long ({len(research_data)} chars), truncating to 12000")
                research_data = research_data[:12000] + "\n[...DATA TRUNCATED...]"

            # Step 4: Build prompt based on data quality
            competitors_list = ", ".join(competitors) if competitors else "None specified"
            
            if has_weak_data:
                # KNOWLEDGE-BASED MODE: No external data, use AI knowledge
                user_prompt = (
                    "You are an expert business strategist and market analyst.\n"
                    "IMPORTANT: No external research data is available for this analysis. "
                    "Provide a general market-based analysis based on your knowledge.\n\n"
                    "Return JSON only with the exact structure specified below. No markdown, no extra text.\n\n"
                    "Expected JSON structure:\n"
                    "{\n"
                    '  "company_overview": {\n'
                    '    "name": str,\n'
                    '    "summary": str,\n'
                    '    "strengths": [str],\n'
                    '    "weaknesses": [str]\n'
                    "  },\n"
                    '  "competitors": [\n'
                    "    {\n"
                    '      "name": str,\n'
                    '      "summary": str,\n'
                    '      "strengths": [str],\n'
                    '      "weaknesses": [str],\n'
                    '      "market_position": str,\n'
                    '      "threat_level": "low" | "medium" | "high"\n'
                    "    }\n"
                    "  ],\n"
                    '  "market_opportunities": [str],\n'
                    '  "market_threats": [str],\n'
                    '  "recommended_strategy": str,\n'
                    '  "quick_wins": [str],\n'
                    '  "swot": {\n'
                    '    "strengths": [str],\n'
                    '    "weaknesses": [str],\n'
                    '    "opportunities": [str],\n'
                    '    "threats": [str]\n'
                    "  }\n"
                    "}\n\n"
                    f"Company: {company}\n"
                    f"Competitors: {competitors_list}\n\n"
                    "Note: Generate a general analysis based on typical market expectations for this type of company."
                )
            else:
                # DATA-BASED MODE: Use research data
                user_prompt = (
                    "You are an expert business strategist and market analyst.\n"
                    "Based on this research data, provide a deep competitor analysis.\n"
                    "Return JSON only with the exact structure specified below. No markdown, no extra text.\n\n"
                    "Expected JSON structure:\n"
                    "{\n"
                    '  "company_overview": {\n'
                    '    "name": str,\n'
                    '    "summary": str,\n'
                    '    "strengths": [str],\n'
                    '    "weaknesses": [str]\n'
                    "  },\n"
                    '  "competitors": [\n'
                    "    {\n"
                    '      "name": str,\n'
                    '      "summary": str,\n'
                    '      "strengths": [str],\n'
                    '      "weaknesses": [str],\n'
                    '      "market_position": str,\n'
                    '      "threat_level": "low" | "medium" | "high"\n'
                    "    }\n"
                    "  ],\n"
                    '  "market_opportunities": [str],\n'
                    '  "market_threats": [str],\n'
                    '  "recommended_strategy": str,\n'
                    '  "quick_wins": [str],\n'
                    '  "swot": {\n'
                    '    "strengths": [str],\n'
                    '    "weaknesses": [str],\n'
                    '    "opportunities": [str],\n'
                    '    "threats": [str]\n'
                    "  }\n"
                    "}\n\n"
                    f"Company: {company}\n"
                    f"Competitors: {competitors_list}\n\n"
                    f"Research Data:\n{research_data}"
                )

            # Step 5: Get AI service and generate
            ai_service = get_ai_service()
            try:
                response = ai_service.generate_response(
                    prompt=user_prompt,
                    system_prompt=(
                        "You are an expert business strategist and market analyst. "
                        "Respond ONLY with valid JSON matching the requested schema. "
                        "No markdown code blocks, no explanations, no extra text."
                    ),
                    temperature=0.3,
                    max_tokens=4096,
                )
                logger.info(f"[AI RAW] Response: {response[:500]}...")
            except AIServiceError as e:
                logger.error(f"AI service error: {e}")
                raise AnalysisServiceError(f"AI analysis failed: {e}")

            # Step 6: Parse JSON with validation and retry
            analysis = None
            retry_count = 0
            max_retries = 2
            
            while analysis is None and retry_count < max_retries:
                try:
                    cleaned = response.strip()
                    # Remove markdown code fences if present
                    if "```json" in cleaned:
                        start = cleaned.find("```json") + 7
                        end = cleaned.find("```", start)
                        cleaned = cleaned[start:end].strip()
                    elif cleaned.startswith("```"):
                        cleaned = cleaned[3:]
                        if cleaned.endswith("```"):
                            cleaned = cleaned[:-3]
                    cleaned = cleaned.strip()

                    analysis = json.loads(cleaned)
                    logger.info(f"[JSON PARSE] Successfully parsed JSON analysis for '{company}'")
                    
                    # Validate required fields
                    required_fields = ["company_overview", "competitors", "swot"]
                    for field in required_fields:
                        if field not in analysis:
                            raise ValueError(f"Missing required field: {field}")
                            
                except (json.JSONDecodeError, ValueError) as e:
                    retry_count += 1
                    if retry_count < max_retries:
                        logger.warning(f"[JSON PARSE] Retry {retry_count}: {e}. Trying with stricter prompt...")
                        # Retry with stricter prompt
                        response = ai_service.generate_response(
                            prompt=(
                                "Return ONLY valid JSON. No text before or after. "
                                "Structure: {\"company_overview\":{},\"competitors\":[],\"swot\":{}}"
                            ),
                            system_prompt="Return valid JSON only. No explanations.",
                            temperature=0.1,
                            max_tokens=2048,
                        )
                    else:
                        logger.error(f"[JSON PARSE] Failed after {max_retries} retries: {e}")
                        raise AnalysisServiceError(f"Invalid JSON response from AI after {max_retries} retries: {e}")

            return analysis

        except Exception as e:
            logger.error(f"Error in analyze_competitors for '{company}': {e}", exc_info=True)
            raise AnalysisServiceError(f"Analysis failed: {str(e)}")

    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL.

        Args:
            url: Full URL string

        Returns:
            Domain name
        """
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            return parsed.netloc
        except Exception:
            return "unknown"

    def _calculate_relevance(self, result: Dict[str, str]) -> float:
        """Calculate relevance score for a search result.

        Args:
            result: Search result dictionary

        Returns:
            Relevance score between 0 and 1
        """
        # Simple scoring based on snippet length and title capitalization
        score = 0.5

        snippet = result.get("snippet", "")
        if snippet:
            score += min(len(snippet) / 200, 0.3)

        title = result.get("title", "")
        if title and any(c.isupper() for c in title):
            score += 0.2

        return min(score, 1.0)


# Singleton instance
_analysis_service: Optional[AnalysisService] = None


def get_analysis_service() -> AnalysisService:
    """Get or create analysis service singleton.

    Returns:
        AnalysisService instance
    """
    global _analysis_service
    if _analysis_service is None:
        _analysis_service = AnalysisService()
        logger.info("Analysis Service singleton created")

    return _analysis_service
