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

    async def run(self, user_input: str, callback: AgentCallback,
                  context_file: str = "", context_content: str = "",
                  context_start_line: int = 0, context_end_line: int = 0,
                  context_selected_code: str = "") -> None:
        logger.info(f"[Agent] Starting for: {user_input[:100]}...")

        system_prompt = self.config.system_prompt
        if context_file and context_content:
            lines_info = ""
            if context_start_line and context_end_line:
                if context_start_line == context_end_line:
                    lines_info = f" (Line {context_start_line})"
                else:
                    lines_info = f" (Lines {context_start_line}-{context_end_line})"

            selected_block = ""
            if context_selected_code and context_start_line and context_end_line:
                selected_block = f"\nSELECTED CODE{lines_info}:\n```\n{context_selected_code[:20000]}\n```\n"

            context_block = (
                f"\n\n---\n"
                f"ACTIVE CONTEXT FILE: {context_file}{lines_info}\n"
                f"When the user says 'this', 'this code', 'this line', 'this comment', "
                f"'这个', '这行', '这段代码', '这个文件', '当前文件', or refers to the file "
                f"without naming it explicitly, they mean the context shown below.\n"
                f"{selected_block}"
                f"FULL FILE CONTENT:\n```\n{context_content[:50000]}\n```\n"
                f"---"
            )
            system_prompt += context_block

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_input),
        ]

        written_files = set()
        original_files = {}  # path -> raw file content from disk (captured before write)
        seen_tool_calls = set()
        tool_call_count = 0
        MAX_TOOL_CALLS = 7

        for round_num in range(self.max_rounds):
            logger.info(f"[Agent] Round {round_num + 1}/{self.max_rounds}")

            try:
                has_new_tool_calls = False
                tool_limit_hit = False
                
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

                    # Tool start — capture file content BEFORE write_file executes
                    elif kind == "on_tool_start":
                        tool_name = event.get("name", "")
                        tool_input = event.get("data", {}).get("input", {})

                        call_key = f"{tool_name}:{json.dumps(tool_input, sort_keys=True)}"
                        if call_key in seen_tool_calls:
                            logger.warning(f"[Agent] Duplicate tool call, skipping: {tool_name}")
                            continue

                        tool_call_count += 1
                        if tool_call_count > MAX_TOOL_CALLS:
                            logger.warning(f"[Agent] Max tool calls ({MAX_TOOL_CALLS}) reached")
                            tool_limit_hit = True
                            break

                        seen_tool_calls.add(call_key)
                        logger.info(f"[Agent] Tool start: {tool_name} (#{tool_call_count})")
                        has_new_tool_calls = True

                        # Capture original file content from disk before write
                        if tool_name == "write_file":
                            path = tool_input.get("path", "")
                            if path and path not in original_files:
                                try:
                                    full_path = Path(self.config.project_root) / path
                                    if full_path.exists() and not _is_binary_file(full_path):
                                        original_files[path] = full_path.read_text(encoding="utf-8", errors="ignore")
                                    else:
                                        original_files[path] = ""  # New file
                                except Exception as e:
                                    logger.error(f"[Agent] Failed to capture original: {e}")
                                    original_files[path] = ""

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

                        await callback.on_tool_end(tool_name, clean_output, duration)

                # === Termination logic ===

                # If tool limit was hit, stop immediately — don't loop further
                if tool_limit_hit:
                    logger.info("[Agent] Tool limit hit, finishing with diffs")
                    await self._emit_diffs(written_files, original_files, callback)
                    await callback.on_done()
                    return

                # If new tools were called this round, continue to next round
                if has_new_tool_calls:
                    logger.info(f"[Agent] Round had {tool_call_count} tool calls total, continuing...")
                    continue

                # No new tools called — AI gave a final response, we're done
                logger.info("[Agent] No new tool calls, task complete")
                await self._emit_diffs(written_files, original_files, callback)
                await callback.on_done()
                return

            except Exception as e:
                logger.error(f"[Agent] Error: {e}", exc_info=True)
                await callback.on_error(str(e))
                return

        # Exhausted all rounds
        logger.warning(f"[Agent] Max rounds ({self.max_rounds}) reached")
        await self._emit_diffs(written_files, original_files, callback)
        await callback.on_done()

    async def _emit_diffs(self, written_files: set, original_files: dict, callback: AgentCallback):
        """Generate diffs for all written files."""
        for path in written_files:
            original = original_files.get(path)
            if original is None:
                continue
            try:
                full_path = Path(self.config.project_root) / path
                if full_path.exists() and not _is_binary_file(full_path):
                    current = full_path.read_text(encoding="utf-8", errors="ignore")
                    if current != original:
                        await callback.on_diff(path, original[:50000], current[:50000])
            except Exception as e:
                logger.error(f"[Agent] Diff error: {e}")

    def clear_history(self):
        pass
