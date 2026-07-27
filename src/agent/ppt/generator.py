"""PPT Generator - 逐页生成高质量 PPT 内容"""

import json
import logging
import re
from typing import Callable, Awaitable

from langchain_core.messages import HumanMessage

from .prompts import SLIDE_PROMPT, COVER_PROMPT

logger = logging.getLogger(__name__)


def _extract_json(text: str) -> dict:
    """从 LLM 响应中提取 JSON"""
    # 1. 直接解析
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    # 2. markdown 代码块
    for pattern in [r'```json\s*([\s\S]*?)```', r'```\s*([\s\S]*?)```']:
        match = re.search(pattern, text)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                continue

    # 3. 花括号提取
    first = text.find('{')
    last = text.rfind('}')
    if first != -1 and last != -1 and last > first:
        try:
            return json.loads(text[first:last + 1])
        except json.JSONDecodeError:
            pass

    raise ValueError(f"无法提取JSON: {text[:200]}")


class PPTGenerator:
    """逐页生成 PPT 内容"""

    def __init__(self, llm, style: str = "tech"):
        self.llm = llm
        from .prompts import STYLE_MAP
        self.style_info = STYLE_MAP.get(style, STYLE_MAP["tech"])
        self.style = style

    async def generate_all(
        self,
        plan: dict,
        on_progress: Callable[[int, int], Awaitable[None]] | None = None
    ) -> dict:
        """根据规划生成完整 PPT

        Args:
            plan: Planner 输出的规划 JSON
            on_progress: 进度回调 (current, total)

        Returns:
            完整 PPT JSON
        """
        topic = plan.get("core_argument", "")
        title = plan.get("title", "")
        slides_plan = plan.get("slides_plan", [])

        # 生成封面页
        cover = await self._generate_cover(title, topic)
        slides = [cover]

        # 逐页生成
        total = len(slides_plan)
        for i, page in enumerate(slides_plan):
            slide = await self._generate_slide(
                topic=topic,
                goal=page.get("goal", ""),
                action_title=page.get("action_title", ""),
                key_evidence=page.get("key_evidence", []),
                slide_type=page.get("slide_type", "content"),
                figure_description=page.get("figure_description", ""),
            )
            slide["index"] = i + 1  # 封面是 index 0
            slides.append(slide)

            if on_progress:
                if hasattr(on_progress, '__await__'):
                    await on_progress(i + 1, total)
                else:
                    on_progress(i + 1, total)

            logger.info(f"[Generator] 页 {i+2}/{total+1}: {slide.get('title', 'N/A')[:50]}")

        # 构建完整 PPT
        ppt = {
            "title": title or topic,
            "subtitle": plan.get("subtitle", ""),
            "slides_count": len(slides),
            "slides": slides,
        }

        return ppt

    async def _generate_cover(self, title: str, topic: str) -> dict:
        """生成封面页"""
        prompt = COVER_PROMPT.format(
            title=title or topic,
            style_name=self.style_info["name"],
        )
        try:
            response = await self.llm.ainvoke([HumanMessage(content=prompt)])
            data = _extract_json(response.content)
            data["layout"] = "cover"
            data["notes"] = data.get("notes", "")
            return data
        except Exception as e:
            logger.warning(f"[Generator] 封面生成失败: {e}")
            return {
                "title": title or topic,
                "subtitle": f"研究报告 | 2026年7月",
                "content": [],
                "layout": "cover",
                "notes": "",
            }

    async def _generate_slide(
        self,
        topic: str,
        goal: str,
        action_title: str,
        key_evidence: list,
        slide_type: str,
        figure_description: str = "",
    ) -> dict:
        """生成单页幻灯片"""
        prompt = SLIDE_PROMPT.format(
            topic=topic,
            goal=goal,
            action_title=action_title,
            figure_description=figure_description or "请为此页设计对应的数据图表或示意图",
            slide_type=slide_type,
            style_name=self.style_info["name"],
        )

        try:
            response = await self.llm.ainvoke([HumanMessage(content=prompt)])
            data = _extract_json(response.content)
            data["layout"] = "content"
            data["slide_type"] = slide_type
            data["notes"] = data.get("notes", "")
            data["so_what"] = data.get("so_what", "")
            data["citation"] = data.get("citation", "")
            return data
        except Exception as e:
            logger.warning(f"[Generator] 幻灯片生成失败: {e}")
            # 返回 fallback
            return {
                "title": action_title or goal,
                "content": [f"• {ev}" for ev in key_evidence[:3]] if key_evidence else ["• 内容生成中..."],
                "layout": "content",
                "slide_type": slide_type,
                "so_what": "",
                "citation": "",
                "notes": "",
            }
