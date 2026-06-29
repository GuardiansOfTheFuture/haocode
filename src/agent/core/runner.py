"""Agent runner - wraps LangGraph graph invocation."""

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph.state import CompiledStateGraph as CompiledGraph

from .config import AppConfig


class AgentRunner:
    """
    Agent runner: wraps LangGraph graph calls.

    Responsibilities:
    - Manage conversation history
    - Build message list
    - Invoke graph
    - Provide sync/async interfaces
    """

    def __init__(self, graph: CompiledGraph, config: AppConfig):
        self._graph = graph
        self._config = config
        self._history: list = []

    def invoke(self, user_input: str) -> dict:
        """
        Synchronously invoke the Agent.

        Returns: final graph state
        """
        messages = self._build_messages(user_input)
        result = self._graph.invoke({"messages": messages})
        self._history = result["messages"]
        return result

    async def astream(self, user_input: str):
        """
        Asynchronously stream Agent events.

        yields: LangGraph stream events
        """
        messages = self._build_messages(user_input)
        async for event in self._graph.astream_events(
            {"messages": messages},
            version="v2",
        ):
            yield event

    def _build_messages(self, user_input: str) -> list:
        """Build the full message list."""
        messages = []
        messages.append(SystemMessage(content=self._config.system_prompt))
        messages.extend(self._history)
        messages.append(HumanMessage(content=user_input))
        return messages

    def clear_history(self):
        """Clear conversation history."""
        self._history = []

    def get_history(self) -> list:
        """Get conversation history."""
        return self._history.copy()
