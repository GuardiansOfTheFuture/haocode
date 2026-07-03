"""Agent Engine - ReAct loop with 3-phase streaming."""

import json
import logging
import asyncio
from pathlib import Path
from langchain_core.messages import HumanMessage, SystemMessage

logger = logging.getLogger(__name__)


def _is_binary_file(path: Path) -> bool:
    binary_extensions = {
        '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.ico', '.svg',
        '.mp3', '.mp4', '.wav', '.avi', '.mov', '.zip', '.rar',
        '.exe', '.dll', '.so', '.dylib', '.pdf', '.doc', '.docx',
    }
    return path.suffix.lower() in binary_extensions


class AgentCallback:
    async def on_token(self, token: str): pass
    async def on_tool_start(self, name: str, args: dict): pass
    async def on_tool_end(self, name: str, result: str, duration: float): pass
    async def on_diff(self, file: str, original: str, modified: str): pass
    async def on_error(self, error: str): pass
    async def on_done(self): pass


class AgentEngine:
    """Agent engine - 3-phase ReAct loop:
    Phase 1: AI acknowledgment (brief response before tools)
    Phase 2: Tool execution (streaming tool calls)
    Phase 3: AI summary (final response after tools)
    """

    def __init__(self, graph, config):
        self.graph = graph
        self.config = config
        self.max_rounds = config.max_tool_rounds
        logger.info(f"AgentEngine initialized: max_rounds={self.max_rounds}")

    async def run(self, user_input: str, callback: AgentCallback) -> None:
        logger.info(f"[Agent] Starting for: {user_input[:100]}...")

        messages = [
            SystemMessage(content=self.config.system_prompt),
            HumanMessage(content=user_input),
        ]

        written_files = set()
        original_files = {}
        seen_tool_calls = set()
        tool_call_count = 0
        MAX_TOOL_CALLS = 6

        for round_num in range(self.max_rounds):
            logger.info(f"[Agent] Round {round_num + 1}/{self.max_rounds}")

            try:
                has_tool_calls = False
                
                async for event in self.graph.astream_events(
                    {"messages": messages},
                    version="v2",
                    config={"recursion_limit": 15},
                ):
                    kind = event.get("event", "")

                    # Stream tokens in real-time
                    if kind == "on_chat_model_stream":
                        chunk = event.get("data", {}).get("chunk", None)
                        if chunk and chunk.content:
                            await callback.on_token(chunk.content)

                    # Tool start
                    elif kind == "on_tool_start":
                        tool_name = event.get("name", "")
                        tool_input = event.get("data", {}).get("input", {})

                        call_key = f"{tool_name}:{json.dumps(tool_input, sort_keys=True)}"
                        if call_key in seen_tool_calls:
                            logger.warning(f"[Agent] Duplicate tool: {tool_name}")
                            continue

                        tool_call_count += 1
                        if tool_call_count > MAX_TOOL_CALLS:
                            logger.warning(f"[Agent] Max tool calls reached")
                            break

                        seen_tool_calls.add(call_key)
                        logger.info(f"[Agent] Tool start: {tool_name}")
                        has_tool_calls = True
                        await callback.on_tool_start(tool_name, tool_input)

                    # Tool end
                    elif kind == "on_tool_end":
                        tool_name = event.get("name", "")
                        output = event.get("data", {}).get("output", "")
                        duration = event.get("data", {}).get("duration", 0)

                        clean_output = str(output) if not isinstance(output, str) else output

                        logger.info(f"[Agent] Tool end: {tool_name}, len={len(clean_output)}")

                        # Track written files for diff
                        if tool_name == "write_file":
                            path = tool_input.get("path", "")
                            if path:
                                written_files.add(path)

                        if tool_name == "read_file":
                            path = tool_input.get("path", "")
                            if path:
                                original_files[path] = clean_output

                        await callback.on_tool_end(tool_name, clean_output, duration)

                # After this round's events
                if has_tool_calls:
                    logger.info(f"[Agent] Had tool calls, continuing...")
                    continue
                else:
                    # No more tool calls - generate diffs for written files
                    for path in written_files:
                        original = original_files.get(path)
                        if not original:
                            continue
                        try:
                            full_path = Path(self.config.project_root) / path
                            if full_path.exists() and not _is_binary_file(full_path):
                                current = full_path.read_text(encoding="utf-8", errors="ignore")
                                if current != original:
                                    await callback.on_diff(path, original[:50000], current[:50000])
                        except Exception as e:
                            logger.error(f"[Agent] Diff error: {e}")

                    logger.info("[Agent] Done")
                    await callback.on_done()
                    return

            except Exception as e:
                logger.error(f"[Agent] Error: {e}", exc_info=True)
                await callback.on_error(str(e))
                return

        logger.warning("[Agent] Max rounds reached")
        await callback.on_error("Maximum rounds reached")

    def clear_history(self):
        pass
