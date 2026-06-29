"""Tools module - register and export all tools."""

from langchain_core.tools import BaseTool
from . import file_ops


def get_all_tools(project_root: str) -> list[BaseTool]:
    """
    Get all available tools.

    Each tool module exports tools via get_tools(project_root).
    """
    tools = []
    tools.extend(file_ops.get_tools(project_root))
    return tools
