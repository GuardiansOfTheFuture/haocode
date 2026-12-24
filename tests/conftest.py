"""Shared fixtures: keep tests independent of the developer's environment."""

import os

import pytest


@pytest.fixture(autouse=True)
def _clear_agent_env(monkeypatch):
    for key in list(os.environ):
        if key.startswith("AGENT_"):
            monkeypatch.delenv(key, raising=False)
