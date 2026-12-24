"""Task Planner - Decompose tasks into steps."""

import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage

logger = logging.getLogger(__name__)


class TaskStep:
    """任务步骤"""

    def __init__(self, id: int, description: str, step_type: str = "execute"):
        self.id = id
        self.description = description
        self.type = step_type  # read, write, execute, analyze
        self.status = "pending"  # pending, running, done, failed
        self.result = None

    def to_dict(self):
        return {
            "id": self.id,
            "description": self.description,
            "type": self.type,
            "status": self.status,
            "result": self.result,
        }


class TaskPlanner:
    """任务规划器 - 使用 LLM 分解任务"""

    def __init__(self, llm):
        self.llm = llm
        logger.info("TaskPlanner initialized")

    async def decompose(self, task: str) -> list[TaskStep]:
        """将任务分解为步骤

        Args:
            task: 任务描述

        Returns:
            任务步骤列表
        """
        logger.info(f"[Planner] Decomposing task: {task[:100]}...")

        prompt = f"""将以下编程任务分解为具体步骤，每个步骤应该是可独立执行的。

任务: {task}

返回 JSON 格式:
{{
  "steps": [
    {{"id": 1, "description": "步骤描述", "type": "read|write|execute|analyze"}},
    ...
  ]
}}

要求:
1. 每个步骤应该是原子操作
2. 步骤之间有依赖关系
3. 优先读取现有代码再修改
4. 最后验证修改结果
5. 只返回JSON，不要其他内容"""

        try:
            messages = [
                SystemMessage(content="你是一个任务规划助手，将需求分解为具体步骤。只返回JSON格式。"),
                HumanMessage(content=prompt),
            ]

            response = await self.llm.ainvoke(messages)
            text = response.content

            # 提取 JSON
            json_match = re.search(r'\{.*\}', text, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                steps = [
                    TaskStep(
                        id=step.get("id", i + 1),
                        description=step.get("description", ""),
                        step_type=step.get("type", "execute"),
                    )
                    for i, step in enumerate(data.get("steps", []))
                ]
                logger.info(f"[Planner] Decomposed into {len(steps)} steps")
                for step in steps:
                    logger.info(f"  Step {step.id}: {step.description} ({step.type})")
                return steps
            else:
                logger.warning("[Planner] Failed to parse JSON, using raw text as single step")
                return [TaskStep(id=1, description=text, step_type="execute")]

        except Exception as e:
            logger.error(f"[Planner] Error decomposing task: {e}", exc_info=True)
            return [TaskStep(id=1, description=task, step_type="execute")]

    def format_steps_for_prompt(self, steps: list[TaskStep]) -> str:
        """将步骤格式化为提示词"""
        lines = ["任务步骤:"]
        for step in steps:
            status_icon = {
                "pending": "⬜",
                "running": "🔄",
                "done": "✅",
                "failed": "❌",
            }.get(step.status, "⬜")
            lines.append(f"{status_icon} {step.id}. {step.description}")
        return "\n".join(lines)
