"""Base class for specialized agents."""

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Awaitable

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import BaseTool

from ..graph import create_agent_graph
from ..state import AgentState

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """Result from a specialized agent run."""
    agent_name: str
    summary: str = ""
    files_read: list[str] = field(default_factory=list)
    files_written: list[str] = field(default_factory=list)
    tool_calls: int = 0
    raw_output: str = ""


class SpecializedAgent:
    """Base class for specialized agents.

    Each agent has:
    - A name and description
    - A restricted set of tools
    - A specialized system prompt

    Termination is AI-driven: the agent stops when it finishes its answer.
    Smart detection: if the agent produces text after using tools, it's done.
    """

    name: str = "base"
    description: str = ""
    system_prompt: str = ""
    allowed_tool_names: list[str] = []

    def __init__(self, llm: BaseChatModel, all_tools: dict[str, BaseTool]):
        self.llm = llm
        # Filter tools to only those allowed for this agent
        self.tools = [
            all_tools[name]
            for name in self.allowed_tool_names
            if name in all_tools
        ]
        if not self.tools:
            logger.warning(f"[{self.name}] No tools available! Check allowed_tool_names.")
        # Pre-compile the graph once
        graph = create_agent_graph(self.llm, self.tools)
        self._compiled = graph.compile()
        logger.info(f"[{self.name}] Initialized with tools: {[t.name for t in self.tools]}")

    async def run(
        self,
        task: str,
        context: str = "",
        on_token: Callable[[str], Awaitable[None]] | None = None,
        on_tool_start: Callable[[str, dict], Awaitable[None]] | None = None,
    ) -> AgentResult:
        """Run the agent on a task.

        Args:
            task: The user's request or orchestrator instruction
            context: Optional context (e.g., file content, previous agent output)
            on_token: Optional callback to stream tokens to caller in real-time
            on_tool_start: Optional callback to notify caller of tool calls

        Returns:
            AgentResult with summary and metadata
        """
        logger.info(f"[{self.name}] Starting task: {task[:100]}...")

        # Build messages
        prompt = task
        if context:
            prompt = f"{task}\n\n---\nContext:\n{context[:30000]}\n---"

        messages = [
            SystemMessage(content=self.system_prompt),
            HumanMessage(content=prompt),
        ]

        result = AgentResult(agent_name=self.name)
        seen_tool_calls = set()
        tool_call_count = 0
        accumulated_text = ""
        has_used_tools = False
        tokens_after_tools = 0

        try:
            async for event in self._compiled.astream_events(
                {"messages": messages},
                version="v2",
                config={"recursion_limit": 100},
            ):
                kind = event.get("event", "")

                if kind == "on_chat_model_stream":
                    chunk = event.get("data", {}).get("chunk", None)
                    if chunk and chunk.content:
                        accumulated_text += chunk.content
                        if on_token:
                            await on_token(chunk.content)
                        # If tools were used and now we're getting text, agent is answering
                        if has_used_tools:
                            tokens_after_tools += 1
                            # Agent is clearly producing its final answer
                            if tokens_after_tools > 20:
                                logger.info(f"[{self.name}] Agent producing final answer, stopping")
                                break

                elif kind == "on_tool_start":
                    tool_name = event.get("name", "")
                    tool_input = event.get("data", {}).get("input", {})
                    call_key = f"{tool_name}:{json.dumps(tool_input, sort_keys=True)}"

                    if call_key in seen_tool_calls:
                        continue
                    seen_tool_calls.add(call_key)
                    tool_call_count += 1
                    has_used_tools = True
                    tokens_after_tools = 0  # Reset counter on new tool call

                    logger.info(f"[{self.name}] Tool: {tool_name} #{tool_call_count}")

                    if on_tool_start:
                        await on_tool_start(tool_name, tool_input)

                    # Track file operations
                    if tool_name == "read_file":
                        path = tool_input.get("path", "")
                        if path and path not in result.files_read:
                            result.files_read.append(path)
                    elif tool_name == "write_file":
                        path = tool_input.get("path", "")
                        if path and path not in result.files_written:
                            result.files_written.append(path)

                elif kind == "on_tool_end":
                    pass

            result.tool_calls = tool_call_count
            result.summary = accumulated_text.strip()
            result.raw_output = accumulated_text

            logger.info(f"[{self.name}] Done. Tools: {tool_call_count}, Read: {len(result.files_read)}, Written: {len(result.files_written)}")

        except Exception as e:
            logger.error(f"[{self.name}] Error: {e}", exc_info=True)
            result.summary = f"Error: {e}"

        return result
