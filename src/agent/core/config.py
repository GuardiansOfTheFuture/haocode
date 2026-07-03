"""App configuration via pydantic-settings."""

from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import Field

# Compute absolute path to .env (project root = parent of src/agent/core/)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"


class AppConfig(BaseSettings):
    """Global configuration loaded from .env file or environment variables."""

    # === Model ===
    default_provider: str = Field(default="mimo", description="mimo / openai / anthropic / ollama")
    default_model: str = Field(default="mimo-v2.5-pro", description="Model name")
    mimo_api_key: str | None = Field(default=None, description="MiMo API Key")
    mimo_base_url: str = Field(default="https://token-plan-cn.xiaomimimo.com/v1", description="MiMo API URL")
    openai_api_key: str | None = Field(default=None, description="OpenAI API Key")
    openai_base_url: str | None = Field(default=None, description="OpenAI API URL")
    anthropic_api_key: str | None = Field(default=None, description="Anthropic API Key")
    ollama_base_url: str = Field(default="http://localhost:11434", description="Ollama URL")

    # === Agent ===
    system_prompt: str = Field(
        default="""You are a coding assistant.

Rules:
- When user asks to do something, first reply with ONE short sentence confirming what you will do.
- Then use tools to execute the task.
- After tools finish, reply with a brief summary of what was done.
- Never repeat yourself.
- For greetings, just reply with a short greeting. No tools.
- Only use tools when user explicitly asks to read/write/modify files.""",
        description="System prompt",
    )
    max_tool_rounds: int = Field(default=5, description="Max tool call rounds")
    temperature: float = Field(default=0.0, description="Model temperature")
    max_tokens: int = Field(default=4096, description="Max output tokens")

    # === Editor ===
    font_family: str = Field(default="Consolas", description="Editor font")
    font_size: int = Field(default=13, description="Editor font size")
    tab_size: int = Field(default=4, description="Tab width")

    # === Terminal ===
    shell: str | None = Field(default=None, description="Shell path")
    terminal_timeout: int = Field(default=30, description="Command timeout (seconds)")

    # === Project ===
    project_root: str = Field(default=".", description="Project root directory")

    # === Database ===
    db_type: str = Field(default="sqlite", description="sqlite / mysql")
    sqlite_path: str = Field(default="data/agent.db", description="SQLite file path")
    mysql_host: str = Field(default="localhost", description="MySQL host")
    mysql_port: int = Field(default=3306, description="MySQL port")
    mysql_user: str = Field(default="root", description="MySQL user")
    mysql_password: str = Field(default="", description="MySQL password")
    mysql_database: str = Field(default="ai_agent", description="MySQL database")

    # === UI ===
    theme: str = Field(default="dark", description="Theme: dark / light")
    language: str = Field(default="zh", description="UI language: zh / en")

    model_config = {
        "env_file": str(_ENV_FILE) if _ENV_FILE.exists() else ".env",
        "env_prefix": "AGENT_",
        "env_file_encoding": "utf-8",
    }
