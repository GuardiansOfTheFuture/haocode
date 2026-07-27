"""Agent Callback interface for streaming events."""

from abc import ABC, abstractmethod


class AgentCallback(ABC):
    """Callback interface for agent streaming events.

    Used by Orchestrator and server.py to receive real-time
    updates during agent execution.
    """

    async def on_token(self, token: str) -> None:
        """Stream a text token."""
        pass

    async def on_thinking(self, thought: str) -> None:
        """Stream a thinking/reasoning step."""
        pass

    async def on_tool_start(self, name: str, args: dict) -> None:
        """Notify that a tool call is starting."""
        pass

    async def on_tool_end(self, name: str, result: str, duration: float) -> None:
        """Notify that a tool call has completed."""
        pass

    async def on_diff(self, file: str, original: str, modified: str) -> None:
        """Emit a diff for a file that was modified."""
        pass

    async def on_error(self, error: str) -> None:
        """Report an error."""
        pass

    async def on_done(self) -> None:
        """Signal that the agent has finished."""
        pass

    async def on_ppt_preview(self, ppt_data: dict) -> None:
        """Send PPT preview data when a PPT is generated or updated."""
        pass
