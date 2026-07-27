"""PPT Reviewer - 自动质量检查与修复"""

import json
import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from .prompts import BAD_TITLE_PATTERNS, REQUIRED_VERBS

logger = logging.getLogger(__name__)

REVIEW_SYSTEM = """你是PPT质量审查专家。审查以下幻灯片，修复问题。

## 审查规则
1. 标题必须是结论句（如"XX提升YY"），不是名词（如"研究背景"）
2. 每页3-4个要点，每条≤25字
3. 结果页(results)必须有so_what解读
4. 内容必须简洁专业

## 输出
返回修复后的完整JSON（{title, content, so_what, citation}），只返回JSON。
"""


class PPTReviewer:
    """分级质量审查"""

    def __init__(self, llm=None):
        self.llm = llm
        self.issues = []

    def check(self, ppt: dict) -> list[dict]:
        """L1: 规则检查（不调用 LLM，零成本）"""
        self.issues = []
        slides = ppt.get("slides", [])

        for i, slide in enumerate(slides):
            title = slide.get("title", "")
            content = slide.get("content", [])
            slide_type = slide.get("slide_type", "")
            so_what = slide.get("so_what", "")

            # 1. Action Title 检查
            if self._is_bad_title(title):
                self.issues.append({
                    "index": i,
                    "type": "BAD_TITLE",
                    "detail": f"标题是名词标签，不是结论句: {title}",
                    "severity": "high"
                })

            # 2. 要点数量检查
            if len(content) > 5:
                self.issues.append({
                    "index": i,
                    "type": "TOO_MANY_POINTS",
                    "detail": f"要点过多({len(content)}条)，建议3-4条",
                    "severity": "medium"
                })
            elif len(content) < 2 and slide_type != "title":
                self.issues.append({
                    "index": i,
                    "type": "TOO_FEW_POINTS",
                    "detail": f"要点过少({len(content)}条)，建议至少2条",
                    "severity": "medium"
                })

            # 3. So What 检查（结果页必须有）
            if slide_type == "results" and not so_what:
                self.issues.append({
                    "index": i,
                    "type": "MISSING_SO_WHAT",
                    "detail": "结果页缺少 so_what 解读",
                    "severity": "high"
                })

            # 4. 引用检查（学术页应该有引用）
            if slide_type in ("background", "results") and not slide.get("citation"):
                self.issues.append({
                    "index": i,
                    "type": "MISSING_CITATION",
                    "detail": "缺少引用来源",
                    "severity": "low"
                })

        return self.issues

    async def fix(self, ppt: dict) -> dict:
        """L2: LLM 修复问题"""
        if not self.llm or not self.issues:
            return ppt

        # 只修复有 high severity 问题的页
        high_issues = [i for i in self.issues if i["severity"] == "high"]
        if not high_issues:
            return ppt

        slides = ppt.get("slides", [])
        fixed_count = 0

        for issue in high_issues:
            idx = issue["index"]
            if idx >= len(slides):
                continue

            slide = slides[idx]

            try:
                prompt = HumanMessage(content=json.dumps({
                    "problem": issue,
                    "slide": slide,
                }, ensure_ascii=False))

                response = await self.llm.ainvoke([
                    SystemMessage(content=REVIEW_SYSTEM),
                    prompt,
                ])

                # 提取修复后的 JSON
                import re
                text = response.content
                first = text.find('{')
                last = text.rfind('}')
                if first != -1 and last != -1:
                    fixed = json.loads(text[first:last + 1])
                    fixed["layout"] = slide.get("layout", "content")
                    fixed["slide_type"] = slide.get("slide_type", "")
                    fixed["notes"] = slide.get("notes", "")
                    slides[idx] = fixed
                    fixed_count += 1
                    logger.info(f"[Reviewer] 修复页 {idx}: {issue['type']}")

            except Exception as e:
                logger.warning(f"[Reviewer] 修复页 {idx} 失败: {e}")

        if fixed_count > 0:
            logger.info(f"[Reviewer] 共修复 {fixed_count} 页")
            ppt["slides"] = slides

        return ppt

    def _is_bad_title(self, title: str) -> bool:
        """检查是否是糟糕的标题（名词标签）"""
        if len(title) < 6:
            return True

        # 匹配已知的坏标题
        for bad in BAD_TITLE_PATTERNS:
            if title.strip() == bad:
                return True

        # 没有动词 → 大概率是标签
        has_verb = any(v in title for v in REQUIRED_VERBS)
        if not has_verb:
            return True

        return False
