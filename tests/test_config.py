"""Tests for AppConfig defaults and AGENT_-prefixed environment overrides."""

from agent.core.config import AppConfig


def test_default_config():
    # _env_file=None keeps the test independent of a local .env file.
    config = AppConfig(_env_file=None)
    assert config.default_provider == "mimo"
    assert config.default_model == "mimo-v2.5-pro"
    assert config.temperature == 0.0
    assert config.max_tool_rounds == 10
    assert config.db_type == "sqlite"
    assert config.theme == "dark"


def test_config_from_env(monkeypatch):
    monkeypatch.setenv("AGENT_DEFAULT_PROVIDER", "openai")
    monkeypatch.setenv("AGENT_DEFAULT_MODEL", "gpt-4o")
    monkeypatch.setenv("AGENT_MAX_TOOL_ROUNDS", "20")
    config = AppConfig(_env_file=None)
    assert config.default_provider == "openai"
    assert config.default_model == "gpt-4o"
    assert config.max_tool_rounds == 20


def test_unprefixed_env_vars_are_ignored(monkeypatch):
    # Regression guard: the README once documented OPENAI_API_KEY / LLM_MODEL,
    # but the code only reads AGENT_-prefixed variables.
    monkeypatch.setenv("OPENAI_API_KEY", "should-not-be-read")
    monkeypatch.setenv("LLM_MODEL", "should-not-be-read")
    config = AppConfig(_env_file=None)
    assert config.openai_api_key is None
    assert config.default_model == "mimo-v2.5-pro"
