"""Orchestrator — sends user messages to writer agent, lets it decide."""

import logging
import re
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from .agent_engine import AgentCallback
from .agents.base import AgentResult
from .agents.writer import WriterAgent
from .config import AppConfig

logger = logging.getLogger(__name__)


def _detect_ppt_request(text: str) -> dict | None:
    """检测是否是 PPT 请求，返回解析结果或 None。

    支持的格式：
    - "帮我制作PPT：关于AI技术"
    - "帮我做一个智能反射面研究报告的ppt"
    - "做一个市场分析报告的PPT 学术风格"
    - "生成一个产品发布PPT"
    """
    # PPT 关键词
    ppt_keywords = ['PPT', 'ppt', '演示文稿', '幻灯片']
    action_keywords = ['帮我制作', '帮我做', '制作', '做一个', '生成一个', '生成', '创建', '做']

    has_ppt_kw = any(kw in text for kw in ppt_keywords)
    has_action_kw = any(kw in text for kw in action_keywords)

    if not (has_ppt_kw and has_action_kw):
        return None

    # 提取主题
    topic = text

    # 去掉 "帮我制作PPT：" 这类前缀（冒号后面是主题）
    colon_match = re.search(r'[：:]\s*(.+)', text)
    if colon_match:
        topic = colon_match.group(1).strip()
        # 冒号后面可能还有动作词，也要清理
        for kw in action_keywords:
            topic = topic.replace(kw, '')
        for kw in ppt_keywords:
            topic = topic.replace(kw, '')
    else:
        # 没有冒号，逐步去掉动作词和 PPT 关键词
        for kw in action_keywords:
            topic = topic.replace(kw, '')
        for kw in ppt_keywords:
            topic = topic.replace(kw, '')

    # 去掉风格词和页数（这些单独处理）
    style_words = ['学术风格', '科研风格', '商务风格', '商业风格', '创意风格',
                   '学术', '科研', '商务', '商业', '创意', '专业', 'professional',
                   'academic', 'business', 'creative']
    for sw in style_words:
        topic = topic.replace(sw, '')

    # 去掉页数描述
    topic = re.sub(r'\d+\s*页', '', topic)

    # 清理多余的 "的"、"一个"、"关于"、空格
    topic = re.sub(r'^[\s的]+', '', topic)
    topic = re.sub(r'[\s的]+$', '', topic)
    topic = re.sub(r'^(一个|关于)', '', topic)
    topic = topic.strip()

    if not topic:
        topic = '演示文稿'

    # 检测风格
    style = 'tech'
    if any(kw in text for kw in ['学术', '科研', '论文', 'academic']):
        style = 'academic'
    elif any(kw in text for kw in ['商业', '融资', '路演', '汇报', 'business']):
        style = 'business'
    elif any(kw in text for kw in ['极简', '简约', 'minimal', '简洁']):
        style = 'minimal'
    elif any(kw in text for kw in ['科技', 'tech', '技术']):
        style = 'tech'

    # 检测页数
    num_slides = 8
    num_match = re.search(r'(\d+)\s*页', text)
    if num_match:
        num_slides = int(num_match.group(1))
        num_slides = max(4, min(20, num_slides))

    return {
        'topic': topic,
        'style': style,
        'num_slides': num_slides,
    }


def _is_binary_file(path: Path) -> bool:
    binary_extensions = {
        '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.ico', '.svg',
        '.mp3', '.mp4', '.wav', '.avi', '.mov', '.zip', '.rar',
        '.exe', '.dll', '.so', '.dylib', '.pdf', '.doc', '.docx',
    }
    return path.suffix.lower() in binary_extensions


class Orchestrator:
    """Simple orchestrator — sends everything to the writer agent.

    The writer agent's system prompt tells it to:
    1. Think about what the user wants
    2. Decide autonomously whether to use tools
    3. Act accordingly
    """

    def __init__(self, llm: BaseChatModel, all_tools: dict[str, BaseTool], config: AppConfig):
        self.config = config
        self.llm = llm
        self.writer = WriterAgent(llm, all_tools)
        logger.info("Orchestrator initialized with writer agent")

    async def run(
        self,
        user_input: str,
        callback: AgentCallback,
        context_file: str = "",
        context_content: str = "",
        context_start_line: int = 0,
        context_end_line: int = 0,
        context_selected_code: str = "",
    ) -> None:
        """Run the orchestrator — send user message to writer agent, let it decide."""
        logger.info(f"[Orchestrator] Input: {user_input[:100]}...")

        # 检测是否是 PPT 请求，直接调用工具（不依赖 LLM 工具调用）
        ppt_request = _detect_ppt_request(user_input)
        if ppt_request:
            logger.info(f"[Orchestrator] PPT request detected: {ppt_request}")
            await self._handle_ppt_request(ppt_request, callback)
            await callback.on_done()
            return

        # Build context string
        context_block = self._build_context(
            context_file, context_content,
            context_start_line, context_end_line,
            context_selected_code,
        )

        try:
            # Pre-capture context file for diff generation
            original_contents: dict[str, str] = {}
            if context_file and context_content:
                try:
                    full_path = Path(self.config.project_root) / context_file
                    if full_path.exists() and not _is_binary_file(full_path):
                        original_contents[context_file] = full_path.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    pass

            # Let the writer agent handle everything
            result = await self.writer.run(
                user_input, context_block,
                on_token=callback.on_token,
                on_tool_start=callback.on_tool_start,
                on_ppt_preview=callback.on_ppt_preview,
            )

            # If failed, fall back to direct LLM
            if result.summary.startswith("Error:"):
                logger.warning("[Orchestrator] Writer failed, falling back to direct LLM")
                await self._fallback_llm(user_input, context_block, callback)
            else:
                # Emit diffs for modified files
                await self._emit_diffs(result, original_contents, callback)

        except Exception as e:
            logger.error(f"[Orchestrator] Error: {e}", exc_info=True)
            await callback.on_error(str(e))

        await callback.on_done()

    async def _handle_ppt_request(self, ppt_request: dict, callback: AgentCallback) -> None:
        """使用企业级 PPT Agent 处理 PPT 请求。"""
        from ..ppt import PPTAgent

        topic = ppt_request['topic']
        style = ppt_request['style']
        num_slides = ppt_request['num_slides']

        try:
            # 创建 PPT Agent
            agent = PPTAgent(self.llm)

            # 运行完整流程，显示 ReAct 过程
            ppt = await agent.run(
                topic=topic,
                style=style,
                num_slides=num_slides,
                on_progress=lambda msg: callback.on_token(f"\n{msg}"),
                on_ppt_preview=callback.on_ppt_preview,
            )

            # 更新共享 PPT 状态
            try:
                import agent.server as server_module

                from ..tools.ppt_tools import PPTData, SlideContent

                # 转换为 PPTData 格式（用于导出）
                ppt_data = PPTData(
                    title=ppt.get("title", topic),
                    subtitle=ppt.get("subtitle", ""),
                    template="default",
                )
                for s in ppt.get("slides", []):
                    slide = SlideContent(
                        title=s.get("title", ""),
                        content=s.get("content", []),
                        layout=s.get("layout", "content"),
                        notes=s.get("notes", ""),
                        subtitle=s.get("subtitle", ""),
                    )
                    ppt_data.slides.append(slide)

                server_module.current_ppt['data'] = ppt_data
            except Exception as e:
                logger.warning(f"[Orchestrator] Failed to update shared PPT state: {e}")

        except Exception as e:
            logger.error(f"[Orchestrator] PPT generation error: {e}", exc_info=True)
            await callback.on_token(f"❌ PPT 生成失败: {e}")

    async def _fallback_llm(self, user_input: str, context: str, callback: AgentCallback):
        """Fallback: use direct LLM call when sub-agents fail (e.g., connection error)."""
        logger.info("[Orchestrator] Using fallback direct LLM call")
        from langchain_core.messages import HumanMessage, SystemMessage

        prompt = user_input
        if context:
            prompt = f"{user_input}\n\n---\nContext:\n{context[:30000]}\n---"

        messages = [
            SystemMessage(content="You are a coding assistant. Answer the user's question directly and concisely."),
            HumanMessage(content=prompt),
        ]
        try:
            response = await self.llm.ainvoke(messages)
            await callback.on_token(response.content)
        except Exception as e:
            logger.error(f"[Orchestrator] Fallback LLM also failed: {e}")
            await callback.on_error(f"Connection error: {e}")

    async def _emit_result(self, result: AgentResult, callback: AgentCallback):
        """Emit an agent's result as tokens."""
        if result.summary:
            await callback.on_token(result.summary)

    async def _emit_diffs(self, write_result: AgentResult, original_contents: dict[str, str], callback: AgentCallback):
        """Generate diffs for files written by the writer agent."""
        for path in write_result.files_written:
            try:
                full_path = Path(self.config.project_root) / path
                if full_path.exists() and not _is_binary_file(full_path):
                    current = full_path.read_text(encoding="utf-8", errors="ignore")
                    original = original_contents.get(path, "")
                    if current != original:
                        await callback.on_diff(path, original[:50000], current[:50000])
            except Exception as e:
                logger.error(f"[Orchestrator] Diff error for {path}: {e}")

    def _build_context(
        self,
        context_file: str,
        context_content: str,
        context_start_line: int,
        context_end_line: int,
        context_selected_code: str,
    ) -> str:
        """Build context string for agents from frontend context."""
        if not context_file or not context_content:
            return ""

        lines_info = ""
        if context_start_line and context_end_line:
            if context_start_line == context_end_line:
                lines_info = f" (Line {context_start_line})"
            else:
                lines_info = f" (Lines {context_start_line}-{context_end_line})"

        selected_block = ""
        if context_selected_code and context_start_line and context_end_line:
            selected_block = f"\nSELECTED CODE{lines_info}:\n```\n{context_selected_code[:20000]}\n```\n"

        return (
            f"ACTIVE CONTEXT FILE: {context_file}{lines_info}\n"
            f"When the user says 'this', 'this code', 'this line', '这个', '这行', '这段代码', "
            f"they mean the context shown below.\n"
            f"{selected_block}"
            f"FULL FILE CONTENT:\n```\n{context_content[:50000]}\n```"
        )
