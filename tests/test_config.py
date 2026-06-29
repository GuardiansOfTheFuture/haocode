"""Tests for config."""

import os
from agent.core.config import AppConfig


def test_default_config():
    config = AppConfig()
    assert config.default_provider == "mimo"
    assert config.default_model == "mimo-v2.5-pro"
    assert config.temperature == 0.0
    assert config.max_tool_rounds == 20


def test_config_from_env(monkeypatch):
    monkeypatch.setenv("AGENT_DEFAULT_PROVIDER", "openai")
    monkeypatch.setenv("AGENT_DEFAULT_MODEL", "gpt-4o")
    config = AppConfig()
    assert config.default_provider == "openai"
    assert config.default_model == "gpt-4o"
