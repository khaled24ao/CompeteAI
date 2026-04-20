"""AI Orchestrator - Multi-model provider support with fallbacks."""
import logging
import json
from typing import Dict, List, Any, Optional, Union
from abc import ABC, abstractmethod
from enum import Enum
from dataclasses import dataclass
import httpx

logger = logging.getLogger(__name__)


class ModelProvider(str, Enum):
    """AI model providers."""
    GROQ = "groq"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    LOCAL = "local"  # For future local models


class ModelTier(str, Enum):
    """Model capability tiers."""
    FAST = "fast"        # Fast & cheap (simple tasks)
    BALANCED = "balanced"  # Good cost/performance
    PREMIUM = "premium"   # Best quality (complex analysis)


@dataclass
class ModelConfig:
    """Model configuration."""
    name: str
    provider: ModelProvider
    tier: ModelTier
    context_window: int
    cost_per_1k_input: float
    cost_per_1k_output: float
    latency_ms: int
    is_available: bool = True


class AIModelInterface(ABC):
    """Abstract interface for AI providers."""

    @abstractmethod
    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> str:
        """Generate completion."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if provider is available."""
        pass


class GroqProvider(AIModelInterface):
    """Groq API provider (fast, Llama 3)."""

    def __init__(self, api_key: str):
        from groq import Groq
        self.client = Groq(api_key=api_key)
        self._available = True

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> str:
        """Generate with Groq."""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = self.client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content

    def is_available(self) -> bool:
        return self._available


class OpenAIProvider(AIModelInterface):
    """OpenAI API provider (GPT-4)."""

    def __init__(self, api_key: str):
        import openai
        self.client = openai.OpenAI(api_key=api_key)
        self._available = True

    def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> str:
        """Generate with OpenAI."""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        response = self.client.chat.completions.create(
            model="gpt-4-turbo-preview",
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content

    def is_available(self) -> bool:
        return self._available


class AIOrchestrator:
    """Orchestrates AI model selection and fallback routing."""

    # Available models registry
    MODELS = {
        "groq_llama3_8b": ModelConfig(
            name="llama-3.1-8b-instant",
            provider=ModelProvider.GROQ,
            tier=ModelTier.FAST,
            context_window=8192,
            cost_per_1k_input=0.00005,  # $0.05 / 1M tokens
            cost_per_1k_output=0.00005,
            latency_ms=150,
        ),
        "groq_llama3_70b": ModelConfig(
            name="llama-3.1-70b-versatile",
            provider=ModelProvider.GROQ,
            tier=ModelTier.PREMIUM,
            context_window=8192,
            cost_per_1k_input=0.00040,  # $0.40 / 1M tokens (planned)
            cost_per_1k_output=0.00040,
            latency_ms=400,
            is_available=True,
        ),
        "openai_gpt4": ModelConfig(
            name="gpt-4-turbo-preview",
            provider=ModelProvider.OPENAI,
            tier=ModelTier.PREMIUM,
            context_window=128000,
            cost_per_1k_input=0.01,
            cost_per_1k_output=0.03,
            latency_ms=1200,
        ),
        "openai_gpt35": ModelConfig(
            name="gpt-3.5-turbo",
            provider=ModelProvider.OPENAI,
            tier=ModelTier.BALANCED,
            context_window=16000,
            cost_per_1k_input=0.0015,
            cost_per_1k_output=0.002,
            latency_ms=800,
        ),
    }

    def __init__(self, prefer_cost_saving: bool = True):
        """Initialize orchestrator.

        Args:
            prefer_cost_saving: If True, prefer cheaper models when possible
        """
        self.prefer_cost_saving = prefer_cost_saving
        self.providers = {}
        self._init_providers()

    def _init_providers(self):
        """Initialize provider connections."""
        from config import Config

        # Groq
        groq_key = Config.GROQ_API_KEY
        if groq_key:
            self.providers[ModelProvider.GROQ] = GroqProvider(groq_key)
            logger.info("Groq provider initialized")
        else:
            logger.warning("Groq API key not found")

        # OpenAI (fallback)
        openai_key = Config.OPENAI_API_KEY
        if openai_key:
            self.providers[ModelProvider.OPENAI] = OpenAIProvider(openai_key)
            logger.info("OpenAI provider initialized")
        else:
            logger.info("OpenAI API key not configured (optional)")

    def select_model(
        self,
        task_type: str,
        required_quality: str = "balanced",
        budget_max_cents: float = 10.0,
    ) -> ModelConfig:
        """Select best model for task.

        Args:
            task_type: Type of task (e.g., 'deep_analysis', 'summary', 'extraction')
            required_quality: 'fast' | 'balanced' | 'premium'
            budget_max_cents: Maximum cost per request in cents

        Returns:
            ModelConfig for selected model
        """
        candidates = []

        for model_id, config in self.MODELS.items():
            if not config.is_available:
                continue
            provider = self.providers.get(config.provider)
            if provider is None or not provider.is_available():
                continue
            # Check cost
            estimated_cost = (config.cost_per_1k_input + config.cost_per_1k_output) * 2  # ~2k tokens
            if estimated_cost > budget_max_cents / 100:
                continue

            score = self._score_model(config, required_quality)
            candidates.append((score, config))

        if not candidates:
            raise RuntimeError("No available models for this request")

        # Sort by score descending
        candidates.sort(key=lambda x: x[0], reverse=True)
        return candidates[0][1]

    def _score_model(
        self,
        config: ModelConfig,
        required_quality: str,
    ) -> float:
        """Score model for task (higher is better)."""
        quality_weights = {
            "fast": {"FAST": 1.0, "BALANCED": 0.5, "PREMIUM": 0.2},
            "balanced": {"FAST": 0.3, "BALANCED": 1.0, "PREMIUM": 0.7},
            "premium": {"FAST": 0.1, "BALANCED": 0.5, "PREMIUM": 1.0},
        }

        base_score = quality_weights.get(required_quality, {}).get(config.tier.value, 0.5)

        # Penalize high latency
        latency_penalty = max(0, (config.latency_ms - 500) / 5000)

        # Penalize cost if cost-saving enabled
        cost_penalty = 0
        if self.prefer_cost_saving:
            cost_penalty = (config.cost_per_1k_input + config.cost_per_1k_output) * 1000

        return base_score - latency_penalty - cost_penalty

    def generate(
        self,
        prompt: str,
        task_type: str = "standard",
        system_prompt: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        force_model: Optional[str] = None,
    ) -> tuple[str, str]:
        """Generate response with smart model selection.

        Args:
            prompt: User prompt
            task_type: Type of task
            system_prompt: System context
            temperature: Sampling temp
            max_tokens: Max output tokens
            force_model: Override model selection

        Returns:
            Tuple of (response_text, model_used)

        Raises:
            RuntimeError: No models available
        """
        import time

        # Select model
        if force_model:
            model = self.MODELS.get(force_model)
            if not model:
                raise ValueError(f"Model {force_model} not found")
        else:
            model = self.select_model(task_type)

        provider = self.providers.get(model.provider)
        if not provider:
            raise RuntimeError(f"Provider {model.provider} not initialized")

        logger.info(f"Using {model.name} (latency={model.latency_ms}ms, cost=${model.cost_per_1k_input}/1k)")

        start = time.time()
        try:
            response = provider.generate(
                prompt=prompt,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            elapsed = (time.time() - start) * 1000
            logger.info(f"Generated {len(response)} chars in {elapsed:.0f}ms using {model.name}")

            # Track cost (will be logged to DB)
            self._track_usage(
                model=model.name,
                provider=model.provider,
                input_tokens=len(prompt) // 4,
                output_tokens=len(response) // 4,
                latency_ms=elapsed,
            )

            return response, model.name

        except Exception as e:
            logger.error(f"Model {model.name} failed: {e}")

            # Fallback logic
            if model.provider == ModelProvider.GROQ and ModelProvider.OPENAI in self.providers:
                logger.info("Falling back to OpenAI...")
                openai_provider = self.providers[ModelProvider.OPENAI]
                return openai_provider.generate(
                    prompt=prompt,
                    system_prompt=system_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                ), "openai_gpt35"

            raise

    def _track_usage(
        self,
        model: str,
        provider: ModelProvider,
        input_tokens: int,
        output_tokens: int,
        latency_ms: float,
    ):
        """Track AI usage for billing/monitoring."""
        # This would write to database
        logger.debug(
            f"AI usage: model={model} provider={provider} "
            f"in={input_tokens} out={output_tokens} latency={latency_ms:.0f}ms"
        )
        # In production: create UsageLog entry in DB


# Global orchestrator instance
_orchestrator: Optional[AIOrchestrator] = None


def get_ai_orchestrator() -> AIOrchestrator:
    """Get singleton AI orchestrator."""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = AIOrchestrator(prefer_cost_saving=True)
    return _orchestrator
