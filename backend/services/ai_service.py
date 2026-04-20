"""AI Service for CompeteAI using Multi-Model Orchestrator."""
import json
import logging
from typing import Dict, List, Optional, Any
from flask import current_app

logger = logging.getLogger(__name__)


class AIServiceError(Exception):
    """Custom exception for AI service errors."""
    pass


class AIService:
    """AI service facade using the multi-model orchestrator.
    
    Provides a simplified interface for generating responses and analyzing
    competitors, with automatic provider fallback and cost optimization.
    """

    def __init__(self, prefer_cost_saving: bool = True):
        """Initialize AI service."""
        self.prefer_cost_saving = prefer_cost_saving
        self._orchestrator = None
        logger.info("Enterprise AI Service initialized")

    @property
    def orchestrator(self):
        """Lazy-load the AI orchestrator."""
        if self._orchestrator is None:
            from backend.services.ai_orchestrator import get_ai_orchestrator
            self._orchestrator = get_ai_orchestrator()
        return self._orchestrator

    def generate_analysis(
        self,
        research_data: Dict[str, Any],
        company: str,
        competitors: List[str],
        task_type: str = "premium"
    ) -> Dict[str, Any]:
        """Generate a professional competitor analysis report."""
        
        mode = research_data.get("_mode", "real_time_web")
        
        system_prompt = (
            "You are a Senior Market Research Analyst and Business Strategist. "
            "Your goal is to provide a high-end, executive-ready competitor analysis report. "
            "Respond ONLY with valid JSON. No conversational text, no markdown code blocks. "
            "If data is missing, use your internal knowledge to provide the most accurate possible estimation."
        )
        
        user_prompt = f"""
        PERFORM DEEP COMPETITOR ANALYSIS FOR: {company}
        COMPETITORS: {', '.join(competitors)}
        
        ANALYSIS MODE: {mode.upper()}
        RESEARCH DATA:
        {json.dumps(research_data, indent=2)}
        
        INSTRUCTIONS:
        1. FORBIDDEN: You are strictly prohibited from using the phrase "is a known competitor" or "offering specialized services".
        2. DATA HANDLING: If research data for a company is marked as [INSUFFICIENT_SEARCH_DATA], DO NOT use placeholders. instead, use your internal business intelligence about the industry to provide a specific, high-quality analysis.
        3. REALISM: Use specific industry terminology (e.g., 'Unit Economics', 'CAC/LTV', 'Moat Analysis').
        4. Synthesize data into a coherent roadmap.
        5. Provide at least 3-4 specific SWOT points that are unique to the business model, not generic business advice.
        6. Suggest 5 'Quick Wins' that are actionable and specific to the industry.
        
        REQUIRED JSON STRUCTURE:
        {{
            "company_overview": {{
                "name": "{company}",
                "summary": "Deep executive summary",
                "strengths": ["list"],
                "weaknesses": ["list"]
            }},
            "competitors": [
                {{
                    "name": "competitor name",
                    "summary": "detailed summary",
                    "strengths": ["list"],
                    "weaknesses": ["list"],
                    "market_position": "strategic position",
                    "threat_level": "low|medium|high"
                }}
            ],
            "swot": {{
                "strengths": [], "weaknesses": [], "opportunities": [], "threats": []
            }},
            "market_opportunities": [],
            "recommended_strategy": "Detailed strategic roadmap",
            "quick_wins": []
        }}
        """

        try:
            response_text, model = self.orchestrator.generate(
                prompt=user_prompt,
                system_prompt=system_prompt,
                task_type=task_type,
                temperature=0.2
            )
            
            cleaned = response_text.strip()
            if "```" in cleaned:
                cleaned = cleaned.split("```")[1]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:].strip()
                cleaned = cleaned.strip()
                
            return json.loads(cleaned)
            
        except Exception as e:
            logger.error(f"AI Analysis failed: {e}", exc_info=True)
            raise AIServiceError(f"Failed to generate analysis: {str(e)}")

    def generate_response(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        task_type: str = "balanced",
        force_model: Optional[str] = None,
    ) -> str:
        """Backward compatibility for standard generation."""
        try:
            response, _ = self.orchestrator.generate(
                prompt=prompt,
                task_type=task_type,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                force_model=force_model,
            )
            return response
        except Exception as e:
            logger.error(f"AI generation error: {e}")
            raise AIServiceError(f"Failed to generate response: {str(e)}")

    def generate(self, prompt, system_prompt=None, temperature=0.7, max_tokens=2048):
        """Standard alias."""
        return self.generate_response(prompt, system_prompt, temperature, max_tokens)


# Singleton instance
_ai_service: Optional[AIService] = None


def get_ai_service() -> AIService:
    """Get or create AI service singleton.
    
    Returns:
        AIService instance
        
    Raises:
        RuntimeError: If AI service cannot be initialized
    """
    global _ai_service
    if _ai_service is None:
        # Check config for preferences
        prefer_cost_saving = current_app.config.get("PREFER_COST_SAVING", True)
        _ai_service = AIService(prefer_cost_saving=prefer_cost_saving)
        logger.info("AI Service singleton created (multi-model orchestrator enabled)")
    return _ai_service

