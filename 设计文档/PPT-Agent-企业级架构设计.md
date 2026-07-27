# PPT Agent 企业级架构设计

## 一、现状分析

### 当前问题
| 问题 | 影响 |
|------|------|
| 单次 LLM 调用，无审查循环 | 内容质量不可控 |
| Prompt 过于简单，缺少 few-shot | LLM 不理解 Action Title 标准 |
| 无结构化质量检查 | 输出格式不稳定 |
| 不支持多轮编辑 | 用户无法微调 |
| JSON 输出被截断 | 生成内容不完整 |
| 混在 orchestrator 中 | 逻辑耦合严重 |

### 目标
- **内容质量**：Action Title ≥ 90% 合格率
- **可靠性**：JSON 解析成功率 ≥ 95%
- **可用性**：支持多轮编辑和反馈
- **可维护性**：独立模块，职责清晰

---

## 二、核心架构

```
用户输入 → PPTAgent.run()
              │
    ┌─────────┼─────────┐
    ▼         ▼         ▼
  Planner  Generator  Reviewer
    │         │         │
    └─────────┼─────────┘
              ▼
          Exporter
              │
              ▼
         .pptx 文件
```

### 组件职责

| 组件 | 职责 | 输入 | 输出 |
|------|------|------|------|
| **Planner** | 分析主题，规划结构 | 用户需求 | 结构化大纲 |
| **Generator** | 逐页生成内容 | 大纲 + 上下文 | PPT JSON |
| **Reviewer** | 质量检查与修改 | 生成的 JSON | 修改后 JSON |
| **Exporter** | 导出 .pptx | PPTData | .pptx 文件 |
| **Editor** | 多轮编辑 | 用户反馈 + 当前 PPT | 更新后 PPT |

---

## 三、Planner（规划器）

### 目标
让 LLM 深入分析研究主题，产出结构化大纲，而非直接生成内容。

### 实现
```python
class PPTPlanner:
    """Step 1: 分析主题 → 生成结构化大纲"""

    async def plan(self, topic: str, style: str) -> PPTPlan:
        # 1. 主题分析（领域识别、关键概念提取）
        analysis = await self._analyze_topic(topic)

        # 2. 生成大纲（论证结构、页级目标）
        outline = await self._generate_outline(topic, analysis, style)

        # 3. Ghost Deck Test（标题串联检查）
        if not outline.passes_ghost_deck():
            outline = await self._refine_outline(outline)

        return outline
```

### 输出示例
```json
{
  "core_argument": "智能反射面通过被动波束赋形，以低成本实现高频谱效率的无线覆盖增强",
  "slides_plan": [
    {
      "index": 1,
      "goal": "建立研究动机和需求",
      "action_title": "传统无线网络面临覆盖盲区和能耗瓶颈",
      "key_evidence": ["5G基站部署成本数据", "覆盖盲区场景示例"],
      "type": "background"
    },
    {
      "index": 2,
      "goal": "解释IRS核心工作原理",
      "action_title": "IRS通过可编程无源反射单元实现电磁波相位调控",
      "key_evidence": ["IRS架构图", "相位调控原理"],
      "type": "methods"
    }
  ]
}
```

---

## 四、Generator（生成器）

### 目标
逐页生成高质量 PPT 内容，每页都是独立的 LLM 调用。

### 为什么逐页生成？
1. 避免 JSON 过大被截断
2. 每页质量更高（LLM 专注一个任务）
3. 失败重试粒度更细
4. 支持并行生成

### 实现
```python
class PPTGenerator:
    """Step 2: 逐页生成 PPT 内容"""

    async def generate(self, plan: PPTPlan, style: str) -> PPTData:
        slides = []

        for page in plan.slides_plan:
            # 每页独立 LLM 调用
            slide = await self._generate_slide(page, style)

            # 验证 Action Title
            if not is_action_title(slide.title):
                slide = await self._fix_title(slide)

            slides.append(slide)

            # 进度回调
            self.on_progress(page.index, total)

        return PPTData(title=plan.title, slides=slides)
```

### 单页生成 Prompt
```
你是学术PPT内容专家。为以下幻灯片生成要点。

## 该页目标
{page.goal}

## 建议的 Action Title
{page.action_title}

## 关键证据
{page.key_evidence}

## 要求
1. 生成3-4个简短要点（每条≤20字）
2. 包含具体数据或案例
3. 如有引用，标注来源(Autor, Year)

返回JSON：
{"title": "...", "content": ["..."], "so_what": "...", "citation": "..."}
```

---

## 五、Reviewer（审查器）

### 目标
自动化质量检查 + LLM 审查 + 自动修复。

### 分级检查
```python
class PPTReviewer:
    """Step 3: 质量检查与自动修复"""

    async def review(self, ppt_data: PPTData) -> ReviewResult:
        issues = []

        # Level 1: 自动化检查（不调用 LLM，零成本）
        for i, slide in enumerate(ppt_data.slides):
            if not is_action_title(slide.title):
                issues.append(Issue(i, "NOT_ACTION_TITLE", slide.title))
            if len(slide.content) > 5:
                issues.append(Issue(i, "TOO_MANY_POINTS", str(len(slide.content))))
            if slide.type == "results" and not slide.so_what:
                issues.append(Issue(i, "MISSING_SO_WHAT"))

        # Level 2: LLM 审查（仅对有问题或重要的页）
        if issues or len(ppt_data.slides) <= 3:
            fixed = await self._llm_review(ppt_data, issues)
            return fixed

        return ReviewResult(ppt_data, issues)

    async def _llm_review(self, ppt, issues):
        """LLM 审查 + 修改"""
        return await self.llm.invoke([
            SystemMessage(REVIEW_SYSTEM_PROMPT),
            HumanMessage(f"问题：{issues}\n\nPPT：{ppt.to_json()}")
        ])
```

### 审查维度
| 维度 | 检查方法 | 成本 |
|------|---------|------|
| Action Title 格式 | 规则检查（含动词、长度>10） | 零 |
| 要点数量 | 规则检查（3-5条） | 零 |
| So What 完整性 | 规则检查 | 零 |
| 引用完整性 | 规则检查 | 零 |
| 论证连贯性 | LLM 审查 | 高 |
| 内容准确性 | LLM 审查 | 高 |
| 语言质量 | LLM 审查 | 高 |

---

## 六、Editor（编辑器）

### 目标
支持多轮自然语言编辑，用户说"把第3页改得技术一点"就能更新。

### 实现
```python
class PPTEditor_:
    """多轮编辑能力"""

    async def edit(self, ppt: PPTData, feedback: str) -> PPTData:
        # 1. 理解用户意图（修改哪些页？怎么改？）
        intent = await self._parse_intent(feedback, ppt)

        # 2. 重新生成目标页
        for target in intent.target_slides:
            new_slide = await self._regenerate_slide(
                old_slide=ppt.slides[target.index],
                instruction=target.instruction
            )
            ppt.slides[target.index] = new_slide

        return ppt

    async def _parse_intent(self, feedback: str, ppt: PPTData) -> EditIntent:
        """解析用户的自然语言编辑意图"""
        # 关键词匹配 + LLM 理解
        pass
```

---

## 七、完整流程

### 初次生成
```
用户: "帮我做一个IRS研究报告的PPT 学术风格"
    │
    ▼
Planner.plan()
    ├── 分析主题 → "IRS" "无线通信" "学术研究"
    ├── 生成大纲 → 8页，论证结构
    └── 展示给用户确认（可选）
    │
    ▼
Generator.generate()
    ├── 页1：生成封面 → {"title": "IRS辅助无线通信研究", ...}
    ├── 页2：生成背景 → {"title": "5G/6G面临...", ...}
    ├── ...
    └── 页8：生成结论 → {"title": "IRS是6G关键技术...", ...}
    │
    ▼
Reviewer.review()
    ├── L1 自动检查 → 2个问题：页5缺少So What，页7要点过多
    ├── L2 LLM 审查 → 修复上述问题
    └── 输出最终版本
    │
    ▼
Exporter.export() → IRS研究报告.pptx
```

### 多轮编辑
```
用户: "第3页太简单了，加点技术细节"
    │
Editor.edit()
    ├── _parse_intent() → 目标：页3，方向：增加技术细节
    ├── _regenerate_slide() → 生成新版页3
    └── 更新 PPT，重新审查
    │
用户: "再加一页关于未来展望的"
    │
Editor.edit()
    ├── _parse_intent() → 新增页，位置：最后
    ├── Generator.generate_slide() → 生成新页
    └── 插入 PPT
```

---

## 八、技术选型建议

### 当前（MiMo）方案
由于 MiMo 不支持工具调用和 function calling，采用：
- **Pipeline 模式**：Planning → Generation → Review → Export
- **单页生成**：每页独立 LLM 调用，避免 JSON 截断
- **规则+LLM 混合审查**：减少 LLM 调用次数
- **独立提示词文件**：`prompts/ppt_planner.txt`、`prompts/ppt_generator.txt` 等

### 如果换用支持 function calling 的模型（GPT-4o / Claude）
- **Agent 模式**：LLM 自主调用工具
- **更自然的交互**：用户改需求时 LLM 自动判断该调用哪个工具
- **更好的上下文管理**：多轮对话中自动保持 PPT 状态

---

## 九、实施优先级

| 优先级 | 模块 | 价值 | 工作量 |
|--------|------|------|--------|
| P0 | 逐页生成 + JSON 提取优化 | 解决内容不可用问题 | 2h |
| P0 | 规则审查（Action Title/So What 检查） | 自动质量把关 | 1h |
| P1 | Planner（结构化大纲） | 提升内容深度 | 2h |
| P1 | LLM 审查（连贯性检查） | 提升整体质量 | 1h |
| P2 | 多轮编辑（Editor） | 用户体验提升 | 3h |
| P2 | 提示词文件独立管理 | 可维护性 | 1h |
