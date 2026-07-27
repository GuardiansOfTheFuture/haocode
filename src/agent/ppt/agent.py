"""PPT Agent - 主控制器，编排 Planner → Generator → Reviewer 流程"""

import json
import logging
import re
from typing import Callable, Awaitable

from langchain_core.messages import HumanMessage
from langchain_core.language_models import BaseChatModel

from .prompts import PLANNER_PROMPT, STYLE_MAP
from .generator import PPTGenerator
from .reviewer import PPTReviewer

logger = logging.getLogger(__name__)


def _extract_json(text: str) -> dict:
    """从 LLM 响应提取 JSON"""
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass
    for pattern in [r'```json\s*([\s\S]*?)```', r'```\s*([\s\S]*?)```']:
        m = re.search(pattern, text)
        if m:
            try:
                return json.loads(m.group(1).strip())
            except json.JSONDecodeError:
                continue
    first = text.find('{')
    last = text.rfind('}')
    if first != -1 and last != -1:
        try:
            return json.loads(text[first:last + 1])
        except json.JSONDecodeError:
            pass
    raise ValueError(f"无法提取JSON: {text[:200]}")


class PPTAgent:
    """企业级 PPT 生成 Agent

    流程: Plan → Generate → Review → Done
    """

    def __init__(self, llm: BaseChatModel, style: str = "tech"):
        self.llm = llm
        self.style = style
        self.style_info = STYLE_MAP.get(style, STYLE_MAP["tech"])
        self.generator = PPTGenerator(llm, style)
        self.reviewer = PPTReviewer(llm)

    async def run(
        self,
        topic: str,
        style: str = "tech",
        num_slides: int = 8,
        on_progress: Callable[[str], Awaitable[None]] | None = None,
        on_ppt_preview: Callable[[dict], Awaitable[None]] | None = None,
    ) -> dict:
        """执行完整的 PPT 生成流程

        Returns:
            PPT JSON 数据
        """
        # ===== Step 0: 参数验证 =====
        if not topic or not topic.strip():
            raise ValueError("主题不能为空")
        num_slides = max(3, min(15, num_slides))

        # 更新风格信息
        self.style = style
        self.style_info = STYLE_MAP.get(style, STYLE_MAP["tech"])

        # ===== Step 1: Plan =====
        style_name = self.style_info["name"]
        if on_progress:
            await on_progress(f"🧠 分析主题，{style_name}风格，规划结构...")

        plan = await self._plan(topic, num_slides)
        if on_progress:
            await on_progress(f"📋 规划完成：{plan.get('title', topic)}，{len(plan.get('slides_plan', []))} 页")

        # ===== Step 2: Generate =====
        if on_progress:
            await on_progress("⚡ 逐页生成内容（每页≤3句+图表占位）...")

        async def _gen_progress(cur: int, tot: int):
            if on_progress and cur % 2 == 0:
                await on_progress(f"⚡ {cur}/{tot}")

        ppt = await self.generator.generate_all(
            plan,
            on_progress=_gen_progress,
        )

        # ===== Step 3: Review =====
        if on_progress:
            await on_progress("🔍 审查质量...")

        issues = self.reviewer.check(ppt)
        if issues:
            issue_count = len([i for i in issues if i["severity"] == "high"])
            if on_progress and issue_count > 0:
                await on_progress(f"🔍 发现 {len(issues)} 个问题，修复中...")
            ppt = await self.reviewer.fix(ppt)

        # ===== Step 4: Done =====
        if on_progress:
            await on_progress(f"✅ 完成：{ppt.get('title', 'PPT')}（{ppt.get('slides_count', 0)} 页）")

        if on_ppt_preview:
            await on_ppt_preview(ppt)

        return ppt

    async def _plan(self, topic: str, num_slides: int) -> dict:
        """Step 1: 规划 PPT 结构"""
        prompt = PLANNER_PROMPT.format(
            topic=topic,
            num_slides=num_slides,
            style_name=self.style_info["name"],
            style_desc=self.style_info["desc"],
        )

        try:
            response = await self.llm.ainvoke([HumanMessage(content=prompt)])
            plan = _extract_json(response.content)
            logger.info(f"[PPTA] Plan: {plan.get('title', 'N/A')}, {len(plan.get('slides_plan', []))} pages")
            return plan
        except Exception as e:
            logger.warning(f"[PPTA] Planner failed: {e}")
            # Fallback: 简单规划
            return self._fallback_plan(topic, num_slides)

    def _fallback_plan(self, topic: str, num_slides: int) -> dict:
        """Planner 的降级方案"""
        slides_plan = []
        for i in range(num_slides):
            if i == 0:
                slides_plan.append({
                    "index": i, "goal": "建立研究背景和动机",
                    "action_title": f"{topic}是当前重要的研究课题",
                    "key_evidence": ["领域发展趋势", "相关统计数据"],
                    "slide_type": "background"
                })
            elif i == num_slides - 1:
                slides_plan.append({
                    "index": i, "goal": "总结核心发现和未来方向",
                    "action_title": f"{topic}具有广阔的发展前景",
                    "key_evidence": ["核心贡献总结", "未来研究方向"],
                    "slide_type": "conclusion"
                })
            else:
                slides_plan.append({
                    "index": i, "goal": f"阐述第{i}个关键论据",
                    "action_title": f"{topic}相关的关键技术分析",
                    "key_evidence": ["技术要点", "应用案例"],
                    "slide_type": "background"
                })

        return {
            "title": topic,
            "subtitle": "研究报告",
            "core_argument": topic,
            "slides_plan": slides_plan,
        }
