"""
学术 PPT 配置模块 - 独立于 Agent 核心逻辑
借鉴 academic-pptx-skill 的设计理念
"""

# ============================================================
# 学术演示类型识别
# ============================================================

PRESENTATION_TYPES = {
    "academic_structured": {
        "name": "学术结构化演示",
        "triggers": ["论文", "学术", "会议", "答辩", "基金", "研究", "期刊", "研讨会", "dissertation", "thesis", "conference", "paper"],
        "priority": "论点结构 → 数据 → 布局 → 美学",
        "description": "用于学术会议、论文答辩、基金申请等正式学术场合"
    },
    "academic_visual": {
        "name": "学术可视化演示",
        "triggers": ["科普", "公众", "演讲", "keynote", "公众演讲", "科学传播"],
        "priority": "视觉叙事 → 情感共鸣 → 论点",
        "description": "用于科普讲座、公众演讲、非专业观众"
    },
    "business": {
        "name": "商业演示",
        "triggers": ["商业", "融资", "汇报", "提案", "投资", "路演"],
        "priority": "商业价值 → 市场分析 → 财务预测",
        "description": "用于商业路演、投资汇报、项目提案"
    },
    "research_update": {
        "name": "研究进展汇报",
        "triggers": ["进展", "汇报", "组会", "lab meeting", "进度"],
        "priority": "进展 → 问题 → 下一步",
        "description": "用于实验室组会、项目进度汇报"
    }
}


# ============================================================
# 学术配色方案
# ============================================================

ACADEMIC_COLOR_SCHEMES = {
    "default": {
        "name": "学术默认",
        "background": "#FFFFFF",
        "primary": "#1F4E79",      # 深海军蓝
        "accent": "#2E75B6",       # 中蓝
        "text": "#333333",         # 深灰文字
        "muted": "#666666",        # 弱化文字
        "highlight": "#C00000",    # 强调色（红色）
        "success": "#2E7D32",      # 成功色（绿色）
        "light_bg": "#F5F7FA",     # 浅灰背景
    },
    "nature": {
        "name": "自然风格",
        "background": "#FFFFFF",
        "primary": "#2E7D32",      # 深绿
        "accent": "#4CAF50",       # 中绿
        "text": "#333333",
        "muted": "#666666",
        "highlight": "#FF6F00",    # 橙色强调
        "success": "#1B5E20",
        "light_bg": "#F1F8E9",
    },
    "medical": {
        "name": "医学风格",
        "background": "#FFFFFF",
        "primary": "#0D47A1",      # 深蓝
        "accent": "#1976D2",       # 中蓝
        "text": "#333333",
        "muted": "#666666",
        "highlight": "#D32F2F",    # 红色
        "success": "#388E3C",
        "light_bg": "#E3F2FD",
    },
    "tech": {
        "name": "科技风格",
        "background": "#FFFFFF",
        "primary": "#212121",      # 深灰
        "accent": "#616161",       # 中灰
        "text": "#333333",
        "muted": "#9E9E9E",
        "highlight": "#1976D2",    # 蓝色
        "success": "#4CAF50",
        "light_bg": "#FAFAFA",
    }
}


# ============================================================
# 字体规范
# ============================================================

TYPOGRAPHY = {
    "title": {
        "size": 28,
        "weight": "bold",
        "description": "幻灯片主标题"
    },
    "action_title": {
        "size": 24,
        "weight": "bold",
        "description": "行动标题（完整句子表达结论）"
    },
    "section": {
        "size": 22,
        "weight": "bold",
        "description": "章节标题"
    },
    "body": {
        "size": 20,
        "weight": "regular",
        "description": "正文要点"
    },
    "caption": {
        "size": 16,
        "weight": "regular",
        "description": "图表说明"
    },
    "citation": {
        "size": 12,
        "weight": "regular",
        "color": "muted",
        "description": "引用标注"
    }
}


# ============================================================
# 幻灯片类型模板
# ============================================================

SLIDE_PATTERNS = {
    "title": {
        "name": "封面页",
        "layout": "centered",
        "elements": ["主标题", "副标题", "作者", "单位", "日期"],
        "rules": [
            "标题醒目，包含会议/项目名称",
            "包含作者姓名和单位",
            "包含日期",
            "可选：包含会议logo或单位logo"
        ]
    },
    "outline": {
        "name": "大纲页",
        "layout": "list",
        "elements": ["章节列表", "当前章节高亮"],
        "rules": [
            "列出主要章节",
            "使用编号",
            "当前章节用颜色高亮"
        ]
    },
    "background": {
        "name": "背景页",
        "layout": "content",
        "elements": ["Action Title", "要点列表", "引用"],
        "rules": [
            "标题是完整的句子，表达研究背景的核心观点",
            "3-5个要点",
            "引用相关文献"
        ]
    },
    "methods": {
        "name": "方法页",
        "layout": "two_column",
        "elements": ["Action Title", "左侧流程图", "右侧要点"],
        "rules": [
            "标题表达方法的创新点",
            "左侧展示方法流程",
            "右侧列出关键步骤"
        ]
    },
    "results": {
        "name": "结果页",
        "layout": "figure_caption",
        "elements": ["Action Title", "图表", "So What 解读", "统计标注"],
        "rules": [
            "标题表达核心发现（不是'结果'）",
            "一页一图表",
            "图表下方有解读",
            "包含统计显著性标注",
            "包含误差棒或置信区间"
        ]
    },
    "comparison": {
        "name": "对比页",
        "layout": "two_column",
        "elements": ["Action Title", "左列方法A", "右列方法B"],
        "rules": [
            "标题表达对比结论",
            "并排展示两种方法",
            "突出差异"
        ]
    },
    "conclusion": {
        "name": "结论页",
        "layout": "list",
        "elements": ["核心贡献", "局限性", "未来工作"],
        "rules": [
            "重申核心贡献（3点以内）",
            "承认局限性",
            "展望未来工作",
            "不是'谢谢'或空白页"
        ]
    },
    "references": {
        "name": "参考文献页",
        "layout": "list",
        "elements": ["引用列表"],
        "rules": [
            "使用标准引用格式",
            "按出现顺序排列",
            "字号12-14pt"
        ]
    },
    "acknowledgment": {
        "name": "致谢页",
        "layout": "centered",
        "elements": ["致谢内容", "联系方式", "QR码"],
        "rules": [
            "感谢资助机构",
            "感谢合作者",
            "包含联系方式或QR码"
        ]
    }
}


# ============================================================
# 学术 QA 检查清单
# ============================================================

ACADEMIC_QA_CHECKLIST = """
## 学术演示文稿 QA 检查清单

### 内容检查
□ 每张内容页都有 Action Title（完整句子，不是主题标签）
□ Ghost Deck Test 通过（仅阅读标题能理解完整论点）
□ 每张结果页只有一个核心图表
□ 每个图表都有"So What"解读
□ 引用的数据都有来源标注
□ 最后有 References 页
□ 结论页是最后一张（不是 Thank You 或空白）

### 设计检查
□ 白色背景（内容页）
□ 单一字体（Arial/Calibri/Helvetica）
□ 正文字体 ≥ 20pt（可从后排阅读）
□ 没有装饰性元素（图标、渐变、剪贴画）
□ 没有下划线装饰（用空白代替）
□ 超过 15 页有章节分隔页

### 学术诚信检查
□ 所有借用的图表都有引用
□ 所有数据都有原始出处
□ 使用了标准引用格式

### 演示逻辑检查
□ 论点逻辑清晰
□ 每页只传达一个核心信息
□ 幻灯片辅助演讲，不替代演讲
"""


# ============================================================
# Action Title 生成指南
# ============================================================

ACTION_TITLE_GUIDE = """
## Action Title 生成指南

### 什么是 Action Title？
Action Title 是一个完整的句子，表达该幻灯片的核心结论或发现。

### 对比示例

❌ 错误（主题标签）：
- "研究背景"
- "实验方法"
- "数据分析"
- "结果"
- "讨论"

✅ 正确（Action Title）：
- "深度学习在图像识别领域取得突破性进展"
- "Transformer 架构在 NLP 任务中全面超越 RNN"
- "我们的方法在三个基准测试中达到 SOTA"
- "迁移学习显著降低标注数据需求"
- "模型在噪声数据上表现稳健"

### 生成规则
1. 标题必须是完整的句子
2. 标题必须表达结论或发现
3. 标题必须可独立理解（不需要看正文）
4. 标题长度：15-25字为宜
"""


# ============================================================
# 学术演示内容生成 Prompt（增强版 - 带审查循环）
# ============================================================

ACADEMIC_PPT_PROMPT = """
你是学术PPT专家。为以下研究主题生成PPT内容。

## 主题：{topic}

## 规则
1. **标题必须是结论句**（如"IRS显著提升频谱效率"），不是名词（如"研究背景"）
2. 每页3-4个要点，每条不超过20字
3. 结果页必须有so_what（核心解读）
4. 最后一页是参考文献

## 输出JSON格式
```json
{{
  "title": "完整研究标题",
  "subtitle": "作者 | 单位 | 2026年7月",
  "slides": [
    {{
      "title": "结论句标题（不是名词）",
      "slide_type": "title",
      "content": ["要点1", "要点2"],
      "so_what": "",
      "notes": "备注"
    }},
    {{
      "title": "另一个结论句标题",
      "slide_type": "background",
      "content": ["要点1", "要点2", "要点3"],
      "so_what": "",
      "notes": "备注"
    }}
  ],
  "references": ["[1] 引用1", "[2] 引用2"]
}}
```

## 要求
- 生成{num_slides}张幻灯片
- slide_type可选: title, outline, background, methods, results, conclusion, references
- results类型的slide必须填写so_what字段
- 只返回JSON，不要其他文字
"""


# ============================================================
# 审查与修改 Prompt
# ============================================================

ACADEMIC_REVIEW_PROMPT = """
审查以下PPT，修复问题后返回完整JSON。

## 审查要点
1. 标题必须是结论句（不是名词）
2. 结果页必须有so_what
3. 内容与主题"{topic}"相关
4. 要点简洁（每条≤20字）

## 原始PPT
```json
{ppt_json}
```

## 输出
返回修改后的完整JSON，只返回JSON。
"""

# ============================================================
# 辅助函数
# ============================================================

def detect_presentation_type(text: str) -> str:
    """检测演示类型"""
    text_lower = text.lower()
    
    for ptype, config in PRESENTATION_TYPES.items():
        for trigger in config["triggers"]:
            if trigger in text_lower:
                return ptype
    
    return "academic_structured"  # 默认学术类型


def get_color_scheme(scheme_name: str = "default") -> dict:
    """获取配色方案"""
    return ACADEMIC_COLOR_SCHEMES.get(scheme_name, ACADEMIC_COLOR_SCHEMES["default"])


def validate_action_title(title: str) -> bool:
    """验证是否是 Action Title"""
    # Action Title 应该是完整句子
    if len(title) < 10:
        return False
    
    # 检查是否包含动词
    action_verbs = ["使", "提升", "降低", "证明", "发现", "表明", "显示", "达到", "超越", "改进", "优化"]
    for verb in action_verbs:
        if verb in title:
            return True
    
    # 英文动词
    action_verbs_en = ["achieves", "improves", "reduces", "demonstrates", "shows", "outperforms", "enables"]
    for verb in action_verbs_en:
        if verb in title.lower():
            return True
    
    return False


def get_qa_checklist() -> str:
    """获取 QA 检查清单"""
    return ACADEMIC_QA_CHECKLIST


def get_slide_pattern(pattern_name: str) -> dict:
    """获取幻灯片类型模板"""
    return SLIDE_PATTERNS.get(pattern_name, SLIDE_PATTERNS["background"])
