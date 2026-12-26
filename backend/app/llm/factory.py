from functools import lru_cache

from app.core.config import get_settings
from app.llm.base import LLMProvider
from app.llm.claude import ClaudeProvider
from app.llm.mock import MockLLMProvider


@lru_cache
def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    if settings.llm_provider == "mock":
        return MockLLMProvider()
    if settings.llm_provider == "claude":
        return ClaudeProvider(
            model=settings.llm_model,
            effort=settings.llm_effort,
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
            refusal_fallback=settings.llm_refusal_fallback,
            api_key=settings.anthropic_api_key,
        )
    raise ValueError(f"Unknown LLM_PROVIDER: {settings.llm_provider!r} (use 'mock' or 'claude')")
