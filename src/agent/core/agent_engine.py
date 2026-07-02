"""Agent Engine - ReAct loop with logging."""

import logging
import asyncio
from pathlib import Path
from typing import AsyncGenerator
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage, ToolMessage

logger = logging.getLogger(__name__)


def _is_binary_file(path: Path) -> bool:
    """检查文件是否是二进制文件"""
    binary_extensions = {
        '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.ico', '.svg',
        '.mp3', '.mp4', '.wav', '.avi', '.mov', '.zip', '.rar',
        '.exe', '.dll', '.so', '.dylib', '.pdf', '.doc', '.docx',
        '.xls', '.xlsx', '.ppt', '.pptx', '.bin', '.dat',
    }
    return path.suffix.lower() in binary_extensions


class AgentCallback:
    """Agent 回调接口"""

    async def on_token(self, token: str):
        pass

    async def on_thinking(self, thought: str):
        pass

    async def on_tool_start(self, name: str, args: dict):
        pass

    async def on_tool_end(self, name: str, result: str, duration: float):
        pass

    async def on_diff(self, file: str, original: str, modified: str):
        pass

    async def on_task_step(self, step: dict):
        pass

    async def on_error(self, error: str):
        pass

    async def on_done(self):
        pass


class AgentEngine:
    """Agent 引擎 - 实现 ReAct 循环

    ReAct: Thought → Action → Observation → ... → Final Answer
    """

    def __init__(self, graph, config):
        self.graph = graph
        self.config = config
        self.conversation_history = []
        self.max_rounds = config.max_tool_rounds
        logger.info(f"AgentEngine initialized: max_rounds={self.max_rounds}")

    async def run(self, user_input: str, callback: AgentCallback) -> None:
        """运行 Agent ReAct 循环

        Args:
            user_input: 用户输入
            callback: 回调接口，用于流式推送事件
        """
        logger.info(f"[Agent] Starting ReAct loop for: {user_input[:100]}...")

        # 添加用户消息
        self.conversation_history.append(
            HumanMessage(content=user_input)
        )

        # 构建消息列表
        messages = [
            SystemMessage(content=self.config.system_prompt),
            *self.conversation_history,
        ]

        # Track original files for diff
        original_files = {}

        # ReAct 循环
        for round_num in range(self.max_rounds):
            logger.info(f"[Agent] Round {round_num + 1}/{self.max_rounds}")

            try:
                # 调用 LLM (流式)
                has_tool_calls = False
                async for event in self.graph.astream_events(
                    {"messages": messages},
                    version="v2",
                ):
                    kind = event.get("event", "")

                    # Token 流式输出
                    if kind == "on_chat_model_stream":
                        chunk = event.get("data", {}).get("chunk", None)
                        if chunk and chunk.content:
                            await callback.on_token(chunk.content)

                    # 工具调用开始
                    elif kind == "on_tool_start":
                        tool_name = event.get("name", "")
                        tool_input = event.get("data", {}).get("input", {})
                        logger.info(f"[Agent] Tool start: {tool_name}, args={tool_input}")
                        has_tool_calls = True
                        await callback.on_tool_start(tool_name, tool_input)

                    # 工具调用结束
                    elif kind == "on_tool_end":
                        tool_name = event.get("name", "")
                        output = event.get("data", {}).get("output", "")
                        duration = event.get("data", {}).get("duration", 0)

                        # 清理工具输出
                        if isinstance(output, str):
                            clean_output = output
                        else:
                            clean_output = str(output)

                        logger.info(f"[Agent] Tool end: {tool_name}, output_len={len(clean_output)}, duration={duration:.2f}ms")

                        # 保存原始文件内容用于 diff
                        if tool_name == "read_file":
                            path = tool_input.get("path", "")
                            if path:
                                original_files[path] = clean_output
                                logger.info(f"[Agent] Stored original content for diff: {path}")

                        await callback.on_tool_end(tool_name, clean_output, duration)

                # 检查是否有工具调用
                if has_tool_calls:
                    # 有工具调用，继续循环
                    logger.info(f"[Agent] Had tool calls, continuing loop")
                    continue
                else:
                    # 没有工具调用，完成
                    logger.info(f"[Agent] No tool calls, ReAct loop completed")

                    # 发送 diff 信息
                    for path, original in original_files.items():
                        try:
                            from pathlib import Path
                            full_path = Path(self.config.project_root) / path
                            if full_path.exists():
                                # 跳过二进制文件
                                if _is_binary_file(full_path):
                                    logger.info(f"[Agent] Skipping binary file: {path}")
                                    continue
                                
                                current = full_path.read_text(encoding="utf-8", errors="ignore")
                                if current != original:
                                    # 限制 diff 大小
                                    if len(original) > 50000:
                                        original = original[:50000] + "\n... (truncated)"
                                    if len(current) > 50000:
                                        current = current[:50000] + "\n... (truncated)"
                                    
                                    logger.info(f"[Agent] Diff detected for {path}")
                                    await callback.on_diff(path, original, current)
                                    logger.info(f"[Agent] Diff sent for {path}")
                        except Exception as e:
                            logger.error(f"[Agent] Error reading file for diff: {e}")

                    logger.info("[Agent] Calling on_done()")
                    try:
                        await callback.on_done()
                        logger.info("[Agent] on_done() completed")
                    except Exception as e:
                        logger.error(f"[Agent] Error calling on_done: {e}", exc_info=True)
                    return

            except Exception as e:
                logger.error(f"[Agent] Error in round {round_num + 1}: {e}", exc_info=True)
                await callback.on_error(str(e))
                return

        # 达到最大轮数
        logger.warning(f"[Agent] Max rounds reached ({self.max_rounds})")
        await callback.on_error(f"Maximum tool call rounds ({self.max_rounds}) reached")

    def clear_history(self):
        """清空对话历史"""
        self.conversation_history = []
        logger.info("[Agent] Conversation history cleared")
