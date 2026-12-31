"""LLM factory - creates ChatModel instances based on config."""

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from .config import AppConfig


def create_llm(config: AppConfig) -> BaseChatModel:
    """
    Factory: create a ChatModel instance from config.

    Supported providers:
    - "mimo": Xiaomi MiMo (OpenAI-compatible protocol)
    - "openai": OpenAI GPT series
    - "anthropic": Anthropic Claude series
    - "ollama": Local Ollama models
    """
    provider = config.default_provider.lower()

    if provider == "mimo":
        return ChatOpenAI(
            model=config.default_model,
            api_key=config.mimo_api_key,
            base_url=config.mimo_base_url,
            temperature=config.temperature,
            streaming=True,
            max_tokens=config.max_tokens,
        )

    if provider == "openai":
        return ChatOpenAI(
            model=config.default_model,
            api_key=config.openai_api_key,
            base_url=config.openai_base_url,
            temperature=config.temperature,
            streaming=True,
        )

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=config.default_model,
            api_key=config.anthropic_api_key,
            temperature=config.temperature,
            streaming=True,
        )

    if provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=config.default_model,
            base_url=config.ollama_base_url,
            temperature=config.temperature,
        )

    raise ValueError(f"Unsupported provider: {provider}")


def list_available_models() -> dict[str, list[str]]:
    """List available models per provider."""
    return {
        "codex": [""],
        "mimo": ["mimo-v2.5-pro", "mimo-v2.5-pro-ultraspeed", "mimo-v2.5"],
        "openai": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"],
        "anthropic": ["claude-sonnet-4-20250514", "claude-3-5-haiku-20241022"],
        "ollama": ["llama3", "qwen2", "codellama"],
    }
