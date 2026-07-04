"""Orchestrator — coordinates specialized agents based on task type."""

import re
import logging
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from .agents.base import AgentResult, SpecializedAgent
from .agents.explorer import ExplorerAgent
from .agents.architect import ArchitectAgent
from .agents.reviewer import ReviewerAgent
from .agents.writer import WriterAgent
from .agent_engine import AgentCallback
from .config import AppConfig

logger = logging.getLogger(__name__)


def _is_binary_file(path: Path) -> bool:
    binary_extensions = {
        '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.ico', '.svg',
        '.mp3', '.mp4', '.wav', '.avi', '.mov', '.zip', '.rar',
        '.exe', '.dll', '.so', '.dylib', '.pdf', '.doc', '.docx',
    }
    return path.suffix.lower() in binary_extensions


# Intent detection patterns
GREETING_PATTERNS = re.compile(
    r'^(hi|hello|hey|你好|嗨|哈喽|早上好|下午好|晚上好|good\s*(morning|afternoon|evening))[\s!！。.]*$',
    re.IGNORECASE
)

READ_ONLY_PATTERNS = [
    re.compile(r'(读取|查看|显示|打开|看看|read|show|open|display|explain|解释|说明|分析|analyze)', re.IGNORECASE),
]

DESIGN_PATTERNS = [
    re.compile(r'(设计|架构|方案|design|architect|plan|规划|蓝图|blueprint)', re.IGNORECASE),
]

REVIEW_PATTERNS = [
    re.compile(r'(审查|检查|review|check|audit|找bug|find\s*bug|代码质量|code\s*quality)', re.IGNORECASE),
]

WRITE_PATTERNS = [
    re.compile(r'(写入|修改|添加|重写|重构|修复|write|modify|add|rewrite|refactor|fix|update|创建|create|实现|implement|注释|comment)', re.IGNORECASE),
]


def detect_intent(text: str) -> str:
    """Detect the user's intent from their message.

    Returns: 'greeting' | 'read' | 'design' | 'review' | 'write' | 'complex'
    """
    stripped = text.strip()

    if GREETING_PATTERNS.match(stripped):
        return "greeting"

    for p in READ_ONLY_PATTERNS:
        if p.search(stripped):
            return "read"

    for p in DESIGN_PATTERNS:
        if p.search(stripped):
            return "design"

    for p in REVIEW_PATTERNS:
        if p.search(stripped):
            return "review"

    for p in WRITE_PATTERNS:
        if p.search(stripped):
            return "write"

    return "complex"


class Orchestrator:
    """Coordinates specialized agents based on task type.

    Replaces the single AgentEngine with a multi-agent approach:
    - Explorer: read-only codebase analysis
    - Architect: design solutions
    - Reviewer: code review
    - Writer: read + write code modifications

    Flow:
    - greeting → direct response
    - read → explorer only
    - design → architect only
    - review → reviewer only
    - write → explorer → writer → reviewer
    - complex → explorer → architect → writer → reviewer
    """

    def __init__(self, llm: BaseChatModel, all_tools: dict[str, BaseTool], config: AppConfig):
        self.config = config
        self.llm = llm

        # Create specialized agents
        self.explorer = ExplorerAgent(llm, all_tools)
        self.architect = ArchitectAgent(llm, all_tools)
        self.reviewer = ReviewerAgent(llm, all_tools)
        self.writer = WriterAgent(llm, all_tools)

        logger.info("Orchestrator initialized with 4 agents: explorer, architect, reviewer, writer")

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
        """Run the orchestrator on a user request.

        Detects intent, dispatches to appropriate agent(s), streams results.
        """
        logger.info(f"[Orchestrator] Input: {user_input[:100]}...")

        # Build context string for agents
        context_block = self._build_context(
            context_file, context_content,
            context_start_line, context_end_line,
            context_selected_code,
        )

        # Detect intent
        intent = detect_intent(user_input)
        logger.info(f"[Orchestrator] Detected intent: {intent}")

        try:
            if intent == "greeting":
                await self._handle_greeting(user_input, callback)

            elif intent == "read":
                await self._handle_read(user_input, context_block, callback)

            elif intent == "design":
                await self._handle_design(user_input, context_block, callback)

            elif intent == "review":
                await self._handle_review(user_input, context_block, callback)

            elif intent == "write":
                await self._handle_write(user_input, context_block, callback)

            else:  # complex
                await self._handle_complex(user_input, context_block, callback)

        except Exception as e:
            logger.error(f"[Orchestrator] Error: {e}", exc_info=True)
            await callback.on_error(str(e))

        # Always signal done, even after errors
        await callback.on_done()

    async def _handle_greeting(self, user_input: str, callback: AgentCallback):
        """Simple greeting — respond directly without any agent."""
        logger.info("[Orchestrator] Handling as greeting")
        # Use LLM directly for a short response
        from langchain_core.messages import HumanMessage, SystemMessage
        messages = [
            SystemMessage(content="You are a friendly coding assistant. Reply with a brief, warm greeting. No tools."),
            HumanMessage(content=user_input),
        ]
        response = await self.llm.ainvoke(messages)
        await callback.on_token(response.content)

    async def _handle_read(self, user_input: str, context: str, callback: AgentCallback):
        """Read-only task — use explorer agent only."""
        logger.info("[Orchestrator] Handling as read (explorer)")

        result = await self.explorer.run(
            user_input, context,
            on_token=callback.on_token,
            on_tool_start=callback.on_tool_start,
        )
        # If agent failed (connection error etc), fall back to direct LLM
        if result.summary.startswith("Error:"):
            logger.warning("[Orchestrator] Explorer failed, falling back to direct LLM")
            await self._fallback_llm(user_input, context, callback)

    async def _handle_design(self, user_input: str, context: str, callback: AgentCallback):
        """Design task — use architect agent only."""
        logger.info("[Orchestrator] Handling as design (architect)")

        result = await self.architect.run(
            user_input, context,
            on_token=callback.on_token,
            on_tool_start=callback.on_tool_start,
        )
        if result.summary.startswith("Error:"):
            logger.warning("[Orchestrator] Architect failed, falling back to direct LLM")
            await self._fallback_llm(user_input, context, callback)

    async def _handle_review(self, user_input: str, context: str, callback: AgentCallback):
        """Review task — use reviewer agent only."""
        logger.info("[Orchestrator] Handling as review (reviewer)")

        result = await self.reviewer.run(
            user_input, context,
            on_token=callback.on_token,
            on_tool_start=callback.on_tool_start,
        )
        if result.summary.startswith("Error:"):
            logger.warning("[Orchestrator] Reviewer failed, falling back to direct LLM")
            await self._fallback_llm(user_input, context, callback)

    async def _handle_write(self, user_input: str, context: str, callback: AgentCallback):
        """Write task — explorer (understand) → writer (execute) → reviewer (verify)."""
        logger.info("[Orchestrator] Handling as write (explorer → writer → reviewer)")

        # Phase 1: Explorer understands the code (silent — no tokens to user)
        explore_result = await self.explorer.run(user_input, context)
        if explore_result.summary.startswith("Error:"):
            logger.warning("[Orchestrator] Explorer failed, falling back to direct LLM")
            await self._fallback_llm(user_input, context, callback)
            return

        # Phase 2: Capture original content of files that writer will modify
        # We need to read them before writer runs
        original_contents = await self._pre_capture_files(user_input, context, explore_result)

        # Phase 3: Writer makes changes — stream tokens to user
        writer_context = f"## Codebase Analysis\n{explore_result.summary}\n\n## Original Request\n{user_input}"
        if context:
            writer_context += f"\n\n## User Context\n{context}"
        write_result = await self.writer.run(
            user_input, writer_context,
            on_token=callback.on_token,
            on_tool_start=callback.on_tool_start,
        )

        # Emit diffs using pre-captured originals
        await self._emit_diffs(write_result, original_contents, callback)

    async def _handle_complex(self, user_input: str, context: str, callback: AgentCallback):
        """Complex task — explorer → architect → writer → reviewer."""
        logger.info("[Orchestrator] Handling as complex (explorer → architect → writer → reviewer)")

        # Phase 1: Explorer (silent)
        explore_result = await self.explorer.run(user_input, context)
        if explore_result.summary.startswith("Error:"):
            logger.warning("[Orchestrator] Explorer failed, falling back to direct LLM")
            await self._fallback_llm(user_input, context, callback)
            return

        # Phase 2: Architect (stream to user)
        design_context = f"## Codebase Analysis\n{explore_result.summary}\n\n## Request\n{user_input}"
        design_result = await self.architect.run(
            user_input, design_context,
            on_token=callback.on_token,
        )

        # Phase 3: Capture originals before writer
        original_contents = await self._pre_capture_files(user_input, context, explore_result)

        # Phase 4: Writer (stream to user)
        writer_context = f"## Architecture Design\n{design_result.summary}\n\n## Original Request\n{user_input}"
        if context:
            writer_context += f"\n\n## User Context\n{context}"
        write_result = await self.writer.run(
            user_input, writer_context,
            on_token=callback.on_token,
            on_tool_start=callback.on_tool_start,
        )

        # Emit diffs
        await self._emit_diffs(write_result, original_contents, callback)

        # Phase 4: Reviewer
        if write_result.files_written:
            await callback.on_token("\n\nReviewing...\n\n")
            review_context = f"Changes: {write_result.summary}\nFiles: {', '.join(write_result.files_written)}"
            review_result = await self.reviewer.run(
                f"Review changes to: {', '.join(write_result.files_written)}",
                review_context,
            )
            if review_result.summary:
                await callback.on_token(f"\n\n**Review:** {review_result.summary}")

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

    async def _pre_capture_files(self, user_input: str, context: str, explore_result: AgentResult) -> dict[str, str]:
        """Read files that might be modified before the writer runs, so we have original content for diffs."""
        original_contents: dict[str, str] = {}

        # Use the files the explorer already identified
        for path in explore_result.files_read:
            try:
                full_path = Path(self.config.project_root) / path
                if full_path.exists() and not _is_binary_file(full_path):
                    original_contents[path] = full_path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                pass

        # Also capture the context file if provided
        if context:
            import re
            match = re.search(r"ACTIVE CONTEXT FILE:\s*(\S+)", context)
            if match:
                ctx_path = match.group(1)
                if ctx_path not in original_contents:
                    try:
                        full_path = Path(self.config.project_root) / ctx_path
                        if full_path.exists() and not _is_binary_file(full_path):
                            original_contents[ctx_path] = full_path.read_text(encoding="utf-8", errors="ignore")
                    except Exception:
                        pass

        logger.info(f"[Orchestrator] Pre-captured {len(original_contents)} files for diff")
        return original_contents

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
