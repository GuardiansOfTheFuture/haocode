"""PPT 制作工具 - 使用 AI 生成高质量 PPT 内容和文件"""

import json
import logging
import os
import re
from pathlib import Path
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# LLM 内容生成 Prompt
PPT_CONTENT_PROMPT = """你是一个专业的PPT内容策划专家，擅长将复杂主题转化为清晰、有说服力的演示文稿。

## 任务
根据以下要求生成PPT内容大纲和每页详细内容。

## 输入信息
- 主题: {topic}
- 风格: {style_description}
- 页数: {num_slides}
- 语言: {language}

## 输出要求
请返回严格的JSON格式，包含以下结构:

{{
  "title": "PPT主标题",
  "subtitle": "副标题或日期",
  "slides": [
    {{
      "title": "幻灯片标题",
      "subtitle": "副标题（可选）",
      "content": [
        "• 要点一：简洁有力的一句话",
        "• 要点二：包含具体数据或案例",
        "• 要点三：支撑论点的证据",
        "• 要点四：行动建议或总结"
      ],
      "notes": "演讲者备注：详细说明和过渡语",
      "layout": "content"
    }}
  ]
}}

## 内容质量要求
1. **与主题紧密相关** - 每页内容必须围绕主题展开，不能是通用模板。严禁生成与主题无关的内容！
2. **数据支撑** - 尽量包含具体的数字、百分比、案例
3. **逻辑清晰** - 页面之间有逻辑递进关系
4. **要点精炼** - 每页3-5个要点，每个要点一句话概括
5. **专业术语** - 使用行业专业术语，体现专业性

## ⚠️ 严格约束
- 你必须严格按照给定的主题"{topic}"生成内容，禁止偏离主题
- 如果主题是"智能反射面研究报告"，所有内容必须围绕智能反射面（IRS/RIS）技术展开
- 不得生成与主题无关的内容（如大语言模型、合成数据等）
- 标题和副标题必须包含主题关键词

## 布局类型说明
- cover: 封面页，包含主标题和副标题
- toc: 目录页，列出各章节标题
- content: 普通内容页，包含标题和要点列表
- two_column: 双栏布局，适合对比展示
- timeline: 时间线布局，适合展示发展历程
- metrics: 数据展示，适合展示关键指标
- summary: 总结页，包含核心结论和下一步行动

## 风格说明
- professional: 专业商务风格，注重数据分析和逻辑推理，适合工作汇报
- creative: 创意设计风格，注重视觉表达和故事性，适合品牌推广
- academic: 学术研究风格，注重规范引用和论证，适合论文答辩
- business: 商业计划风格，注重市场分析和财务预测，适合融资路演

请直接返回JSON，不要有其他文字。
"""

@dataclass
class SlideContent:
    """幻灯片内容"""
    title: str
    content: List[str] = field(default_factory=list)
    layout: str = "title_and_content"
    notes: str = ""
    subtitle: str = ""
    image_placeholder: str = ""  # 图片占位描述
    chart_data: Dict[str, Any] = field(default_factory=dict)  # 图表数据

@dataclass
class PPTData:
    """PPT 完整数据"""
    title: str
    subtitle: str = ""
    author: str = "HaoCode AI"
    slides: List[SlideContent] = field(default_factory=list)
    template: str = "default"
    theme: Dict[str, str] = field(default_factory=dict)

# PPT 模板定义 - 更专业的配色
PPT_TEMPLATES = {
    "default": {
        "name": "商务蓝",
        "primary_color": "#1A365D",
        "secondary_color": "#2B6CB0",
        "accent_color": "#4299E1",
        "bg_color": "#FFFFFF",
        "text_color": "#1A202C",
        "light_bg": "#EBF8FF",
        "gradient": "linear-gradient(135deg, #1A365D, #2B6CB0)"
    },
    "modern": {
        "name": "现代紫",
        "primary_color": "#553C9A",
        "secondary_color": "#6B46C1",
        "accent_color": "#9F7AEA",
        "bg_color": "#FFFFFF",
        "text_color": "#1A202C",
        "light_bg": "#FAF5FF",
        "gradient": "linear-gradient(135deg, #553C9A, #6B46C1)"
    },
    "dark": {
        "name": "暗夜黑",
        "primary_color": "#0D1117",
        "secondary_color": "#161B22",
        "accent_color": "#58A6FF",
        "bg_color": "#0D1117",
        "text_color": "#C9D1D9",
        "light_bg": "#161B22",
        "gradient": "linear-gradient(135deg, #0D1117, #161B22)"
    },
    "gradient": {
        "name": "活力橙",
        "primary_color": "#C05621",
        "secondary_color": "#DD6B20",
        "accent_color": "#ED8936",
        "bg_color": "#FFFFFF",
        "text_color": "#1A202C",
        "light_bg": "#FFFAF0",
        "gradient": "linear-gradient(135deg, #C05621, #DD6B20)"
    },
    "minimal": {
        "name": "极简灰",
        "primary_color": "#1A202C",
        "secondary_color": "#4A5568",
        "accent_color": "#718096",
        "bg_color": "#FFFFFF",
        "text_color": "#1A202C",
        "light_bg": "#F7FAFC",
        "gradient": "linear-gradient(135deg, #1A202C, #4A5568)"
    },
    "nature": {
        "name": "自然绿",
        "primary_color": "#22543D",
        "secondary_color": "#276749",
        "accent_color": "#48BB78",
        "bg_color": "#FFFFFF",
        "text_color": "#1A202C",
        "light_bg": "#F0FFF4",
        "gradient": "linear-gradient(135deg, #22543D, #276749)"
    }
}


def analyze_topic(topic: str) -> Dict[str, Any]:
    """分析主题，提取关键信息"""
    # 提取关键词
    keywords = []
    patterns = [
        r'AI|人工智能|机器学习|深度学习|大模型|LLM',
        r'产品|项目|业务|商业模式',
        r'技术|架构|系统|平台',
        r'市场|营销|推广|运营',
        r'数据|分析|报告|研究',
        r'设计|创意|品牌|视觉',
        r'管理|团队|组织|流程',
    ]
    
    for pattern in patterns:
        if re.search(pattern, topic, re.IGNORECASE):
            keywords.append(pattern.split('|')[0])
    
    return {
        "keywords": keywords,
        "is_tech": any(k in topic for k in ['AI', '技术', '系统', '架构', '开发']),
        "is_business": any(k in topic for k in ['商业', '市场', '营销', '运营', '产品']),
        "is_academic": any(k in topic for k in ['研究', '分析', '报告', '学术']),
    }


def generate_ppt_content(topic: str, num_slides: int = 8, style: str = "professional", language: str = "zh") -> PPTData:
    """生成高质量 PPT 内容结构 (基础版本，不依赖 LLM)"""
    logger.info(f"[PPT] 生成内容: topic={topic}, slides={num_slides}, style={style}")
    
    # 分析主题
    analysis = analyze_topic(topic)
    
    # 根据主题和风格生成 PPT 结构
    ppt = PPTData(
        title=topic,
        subtitle=f"由 HaoCode AI 生成",
        template="default"
    )
    
    # 封面 - 专业设计
    ppt.slides.append(SlideContent(
        title=topic,
        content=[],
        subtitle=f"专业分析报告 · {get_current_date()}",
        layout="cover",
        notes="封面幻灯片 - 确保主题清晰，视觉冲击力强"
    ))
    
    # 目录页 - 清晰的结构
    if num_slides >= 6:
        ppt.slides.append(SlideContent(
            title="目录",
            content=get_toc_content(style, num_slides),
            layout="toc",
            notes="目录页 - 让观众了解整体结构"
        ))
    
    # 根据风格生成内容页
    content_slides = generate_content_slides(topic, num_slides - 2, style, analysis)
    ppt.slides.extend(content_slides)
    
    # 总结页 - 专业收尾
    ppt.slides.append(SlideContent(
        title="总结与展望",
        content=get_summary_content(topic, style),
        layout="summary",
        notes="总结页 - 强化关键信息，引导下一步行动"
    ))
    
    logger.info(f"[PPT] 生成完成: {len(ppt.slides)} 张幻灯片")
    return ppt


async def generate_ppt_content_with_llm(
    topic: str,
    num_slides: int = 8,
    style: str = "professional",
    language: str = "zh",
    llm = None,
    template: str = "default",
    enable_review: bool = True
) -> PPTData:
    """使用 LLM 生成高质量 PPT 内容（学术风格支持审查循环）

    Args:
        topic: PPT 主题
        num_slides: 幻灯片数量
        style: 风格（academic 会启用审查循环）
        language: 语言
        llm: LLM 实例
        template: 模板
        enable_review: 是否启用审查循环（仅学术风格生效）
    """
    # 验证参数
    if not topic or not topic.strip():
        raise ValueError("PPT 主题不能为空")
    if not isinstance(num_slides, int) or num_slides < 1:
        num_slides = 8
    num_slides = min(num_slides, 30)

    logger.info(f"[PPT] 使用 LLM 生成内容: topic={topic}, slides={num_slides}, style={style}")

    if llm is None:
        logger.warning("[PPT] LLM 未提供，降级到基础生成")
        return generate_ppt_content(topic, num_slides, style, language)

    # 导入学术配置
    try:
        from .academic_ppt_config import (
            ACADEMIC_PPT_PROMPT,
            ACADEMIC_REVIEW_PROMPT,
            detect_presentation_type,
            get_color_scheme,
            get_qa_checklist
        )
        has_academic_config = True
    except ImportError:
        has_academic_config = False

    # 风格描述
    style_descriptions = {
        "professional": "专业商务风格，注重数据分析和逻辑推理，适合工作汇报和项目提案",
        "creative": "创意设计风格，注重视觉表达和故事性，适合品牌推广和创意展示",
        "academic": "学术研究风格，注重规范引用和论证，适合论文答辩和学术报告",
        "business": "商业计划风格，注重市场分析和财务预测，适合融资路演和商业计划"
    }

    # 根据风格选择 Prompt
    if style == "academic" and has_academic_config:
        prompt = ACADEMIC_PPT_PROMPT.format(topic=topic, num_slides=num_slides, language=language)
        logger.info("[PPT] 使用学术专用 Prompt")
    else:
        prompt = PPT_CONTENT_PROMPT.format(
            topic=topic,
            style_description=style_descriptions.get(style, style_descriptions["professional"]),
            num_slides=num_slides,
            language=language
        )

    def _extract_json(text: str) -> dict:
        """从 LLM 响应中提取 JSON，支持多种格式"""
        # 1. 尝试直接解析
        try:
            return json.loads(text.strip())
        except json.JSONDecodeError:
            pass

        # 2. 尝试提取 markdown 代码块
        patterns = [
            r'```json\s*([\s\S]*?)```',
            r'```\s*([\s\S]*?)```',
            r'\{[\s\S]*\}',  # 匹配最外层的 {}
        ]
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                try:
                    json_str = match.group(1) if match.lastindex else match.group(0)
                    return json.loads(json_str.strip())
                except (json.JSONDecodeError, IndexError):
                    continue

        # 3. 尝试找到第一个 { 和最后一个 }
        first_brace = text.find('{')
        last_brace = text.rfind('}')
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            try:
                return json.loads(text[first_brace:last_brace + 1])
            except json.JSONDecodeError:
                pass

        raise ValueError(f"无法从 LLM 响应中提取 JSON: {text[:200]}...")

    try:
        from langchain_core.messages import HumanMessage

        # ========== 阶段一：生成初稿 ==========
        logger.info("[PPT] 阶段一：生成初稿...")
        messages = [HumanMessage(content=prompt)]
        response = await llm.ainvoke(messages)
        logger.info(f"[PPT] 初稿生成完成: {len(response.content)} 字符")
        logger.debug(f"[PPT] LLM 原始响应: {response.content[:500]}...")

        # 解析 JSON
        content_json = _extract_json(response.content)
        logger.info(f"[PPT] JSON 解析成功，标题: {content_json.get('title', 'N/A')}")

        # ========== 阶段二：审查与修改（仅学术风格） ==========
        if style == "academic" and has_academic_config and enable_review:
            logger.info("[PPT] 阶段二：审查与修改...")
            try:
                # 构造审查提示词
                review_prompt = ACADEMIC_REVIEW_PROMPT.format(
                    topic=topic,
                    ppt_json=json.dumps(content_json, ensure_ascii=False, indent=2)
                )
                review_messages = [HumanMessage(content=review_prompt)]
                review_response = await llm.ainvoke(review_messages)
                logger.info(f"[PPT] 审查完成: {len(review_response.content)} 字符")

                # 解析审查后的 JSON
                reviewed_json = _extract_json(review_response.content)

                # 使用审查后的版本（如果解析成功）
                if isinstance(reviewed_json, dict) and "slides" in reviewed_json:
                    content_json = reviewed_json
                    logger.info("[PPT] 使用审查后的版本")
                else:
                    logger.warning("[PPT] 审查结果格式异常，使用初稿")
            except Exception as e:
                logger.warning(f"[PPT] 审查过程出错，使用初稿: {e}")

        # 转换为 PPTData
        ppt_data = parse_llm_response(content_json, template, style)

        # 添加 QA 检查清单到备注
        if style == "academic" and has_academic_config:
            qa_checklist = get_qa_checklist()
            if ppt_data.slides:
                ppt_data.slides[-1].notes += f"\n\n{qa_checklist}"

        logger.info(f"[PPT] 生成完成: {len(ppt_data.slides)} 张幻灯片")
        return ppt_data

    except json.JSONDecodeError as e:
        logger.error(f"[PPT] JSON 解析失败: {e}")
        logger.info("[PPT] 降级到基础生成")
        return generate_ppt_content(topic, num_slides, style, language)

    except Exception as e:
        logger.error(f"[PPT] LLM 生成失败: {e}")
        logger.info("[PPT] 降级到基础生成")
        return generate_ppt_content(topic, num_slides, style, language)


def parse_llm_response(content_json: Dict[str, Any], template: str = "default", style: str = "professional") -> PPTData:
    """解析 LLM 返回的 JSON 为 PPTData"""
    # 验证输入类型
    if not isinstance(content_json, dict):
        raise ValueError(f"Expected JSON object, got {type(content_json).__name__}")

    ppt = PPTData(
        title=content_json.get("title", "演示文稿"),
        subtitle=content_json.get("subtitle", ""),
        author="HaoCode AI",
        template=template
    )
    
    # 学术风格特殊字段
    references = content_json.get("references", [])
    
    for slide_json in content_json.get("slides", []):
        # 处理内容 - 确保是列表格式
        content = slide_json.get("content", [])
        if isinstance(content, str):
            content = [line.strip() for line in content.split('\n') if line.strip()]
        
        # 确保每条内容以 • 开头
        processed_content = []
        for item in content:
            item = item.strip()
            if item and not item.startswith('•') and not item.startswith('-') and not item.startswith('*'):
                item = f"• {item}"
            if item:
                processed_content.append(item)
        
        # 学术风格：添加 So What 解读
        so_what = slide_json.get("so_what", "")
        if so_what and style == "academic":
            processed_content.append(f"\n💡 核心解读: {so_what}")
        
        # 学术风格：添加引用来源
        citation = slide_json.get("citation", "")
        if citation and style == "academic":
            processed_content.append(f"\n📚 来源: {citation}")
        
        # 构建备注
        notes = slide_json.get("notes", "")
        
        # 学术风格：添加图表描述到备注
        figure_desc = slide_json.get("figure_description", "")
        if figure_desc and style == "academic":
            notes += f"\n\n图表描述: {figure_desc}"
        
        slide = SlideContent(
            title=slide_json.get("title", ""),
            content=processed_content,
            layout=slide_json.get("layout", "content"),
            notes=notes,
            subtitle=slide_json.get("subtitle", "")
        )
        ppt.slides.append(slide)
    
    # 学术风格：添加参考文献页
    if style == "academic" and references:
        ref_content = []
        for i, ref in enumerate(references, 1):
            if not ref.startswith("["):
                ref = f"[{i}] {ref}"
            ref_content.append(ref)
        
        ref_slide = SlideContent(
            title="参考文献 / References",
            content=ref_content,
            layout="content",
            notes="引用的所有文献列表"
        )
        ppt.slides.append(ref_slide)
    
    return ppt


def get_current_date() -> str:
    """获取当前日期"""
    from datetime import datetime
    return datetime.now().strftime("%Y年%m月")


def get_toc_content(style: str, num_slides: int) -> List[str]:
    """获取目录内容"""
    sections = []
    if style == "professional":
        sections = ["背景与现状", "核心问题", "解决方案", "实施计划", "预期效果", "风险控制"]
    elif style == "creative":
        sections = ["创意灵感", "设计理念", "方案展示", "技术实现", "市场推广", "案例参考"]
    elif style == "academic":
        sections = ["研究背景", "文献综述", "研究方法", "数据分析", "研究发现", "结论建议"]
    elif style == "business":
        sections = ["执行摘要", "市场分析", "商业模式", "竞争优势", "财务预测", "融资需求"]
    else:
        sections = [f"第 {i+1} 部分" for i in range(6)]
    
    return [f"{i+1}. {s}" for i, s in enumerate(sections[:min(num_slides-2, 6)])]


def get_summary_content(topic: str, style: str) -> List[str]:
    """获取总结内容"""
    if style == "professional":
        return [
            "✓ 核心结论：基于数据分析得出的关键发现",
            "✓ 主要成果：项目/方案的核心价值体现",
            "✓ 下一步行动：明确的执行计划和时间表",
            "✓ 长期愿景：可持续发展的战略方向"
        ]
    elif style == "business":
        return [
            "✓ 市场机会：庞大的市场规模和增长潜力",
            "✓ 竞争优势：独特的价值主张和核心壁垒",
            "✓ 财务预期：3-5年的收入和利润预测",
            "✓ 融资需求：资金用途和预期回报"
        ]
    else:
        return [
            "✓ 关键要点回顾",
            "✓ 主要结论",
            "✓ 下一步行动",
            "✓ Q&A 问答环节"
        ]


def generate_content_slides(topic: str, num_slides: int, style: str, analysis: Dict) -> List[SlideContent]:
    """生成高质量内容幻灯片"""
    slides = []
    
    # 专业的幻灯片内容结构
    structures = get_style_structures(style)
    
    for i in range(min(num_slides, len(structures))):
        slide_data = structures[i]
        slides.append(SlideContent(
            title=slide_data["title"],
            content=slide_data["content"],
            layout=slide_data.get("layout", "content"),
            notes=slide_data.get("notes", ""),
            image_placeholder=slide_data.get("image", ""),
            subtitle=slide_data.get("subtitle", "")
        ))
    
    # 补充额外幻灯片
    while len(slides) < num_slides:
        idx = len(slides) + 1
        slides.append(SlideContent(
            title=f"详细分析 {idx}",
            content=get_filler_content(style, idx),
            layout="content",
            notes=f"第 {idx} 部分详细内容"
        ))
    
    return slides


def get_style_structures(style: str) -> List[Dict]:
    """获取不同风格的幻灯片结构"""
    
    structures = {
        "professional": [
            {
                "title": "背景与现状",
                "subtitle": "行业发展趋势分析",
                "content": [
                    "• 行业规模：全球市场规模预计达到 XX 亿美元",
                    "• 增长趋势：年复合增长率 XX%，呈现加速态势",
                    "• 技术驱动：AI、大数据等新技术推动行业变革",
                    "• 政策环境：国家政策大力支持，行业发展环境优化"
                ],
                "layout": "two_column",
                "image": "行业趋势图表",
                "notes": "用数据说话，展示行业规模和增长趋势"
            },
            {
                "title": "核心问题分析",
                "subtitle": "当前面临的主要挑战",
                "content": [
                    "• 效率瓶颈：传统模式效率低下，无法满足快速增长的需求",
                    "• 成本压力：运营成本持续上升，利润空间受到挤压",
                    "• 技术落后：现有技术架构难以支撑业务创新",
                    "• 人才短缺：专业人才供给不足，制约发展速度"
                ],
                "layout": "content",
                "image": "问题分析框架图",
                "notes": "深入分析问题根源，为解决方案铺垫"
            },
            {
                "title": "解决方案概述",
                "subtitle": "创新解决方案设计",
                "content": [
                    "• 技术升级：引入先进技术架构，提升系统性能",
                    "• 流程优化：重构业务流程，提高运营效率",
                    "• 模式创新：探索新的商业模式，开拓增长空间",
                    "• 人才培养：建立人才培养体系，打造核心团队"
                ],
                "layout": "content",
                "image": "解决方案架构图",
                "notes": "针对问题提出系统性解决方案"
            },
            {
                "title": "实施计划",
                "subtitle": "分阶段推进策略",
                "content": [
                    "• 第一阶段（1-3月）：需求调研、方案设计、资源准备",
                    "• 第二阶段（4-6月）：核心开发、系统集成、测试验证",
                    "• 第三阶段（7-9月）：试运行、优化调整、培训推广",
                    "• 第四阶段（10-12月）：全面推广、持续优化、效果评估"
                ],
                "layout": "timeline",
                "image": "项目时间线甘特图",
                "notes": "明确时间节点和里程碑"
            },
            {
                "title": "预期效果",
                "subtitle": "量化目标与收益",
                "content": [
                    "• 效率提升：运营效率提升 40%以上",
                    "• 成本降低：综合成本降低 25%-30%",
                    "• 收入增长：预计年收入增长 50%以上",
                    "• 用户满意：客户满意度达到 95%以上"
                ],
                "layout": "metrics",
                "image": "KPI 指标仪表盘",
                "notes": "用具体数字展示预期效果"
            },
            {
                "title": "风险控制",
                "subtitle": "风险识别与应对策略",
                "content": [
                    "• 技术风险：建立技术储备，制定应急预案",
                    "• 市场风险：持续市场调研，灵活调整策略",
                    "• 运营风险：完善管理制度，加强过程监控",
                    "• 财务风险：合理预算规划，预留风险资金"
                ],
                "layout": "content",
                "image": "风险矩阵图",
                "notes": "展示风险意识和应对能力"
            }
        ],
        "creative": [
            {
                "title": "创意灵感",
                "subtitle": "灵感来源与设计理念",
                "content": [
                    "• 用户洞察：深入理解目标用户的真实需求",
                    "• 趋势捕捉：把握行业最新设计趋势",
                    "• 跨界借鉴：从不同领域获取创新灵感",
                    "• 情感连接：建立与用户的情感共鸣"
                ],
                "layout": "mood_board",
                "image": "情绪板/灵感图",
                "notes": "展示创意的来源和设计思考"
            },
            {
                "title": "设计理念",
                "subtitle": "核心设计原则",
                "content": [
                    "• 简约至上：去除冗余，保留核心价值",
                    "• 用户中心：以用户体验为核心驱动力",
                    "• 美学追求：注重视觉美感和品质感",
                    "• 创新突破：敢于尝试，打破常规"
                ],
                "layout": "content",
                "image": "设计原则示意图",
                "notes": "阐述设计理念和原则"
            }
        ],
        "academic": [
            {
                "title": "研究背景",
                "subtitle": "研究问题的提出",
                "content": [
                    "• 研究领域：明确研究所属学科领域",
                    "• 问题提出：基于文献梳理提出研究问题",
                    "• 研究意义：理论价值和实践意义",
                    "• 研究目标：明确的研究目标和预期成果"
                ],
                "layout": "content",
                "image": "研究框架图",
                "notes": "清晰阐述研究的背景和意义"
            },
            {
                "title": "文献综述",
                "subtitle": "国内外研究现状",
                "content": [
                    "• 国外研究：梳理国外相关研究成果",
                    "• 国内研究：总结国内研究进展",
                    "• 研究评述：现有研究的贡献与不足",
                    "• 研究空白：发现研究空白和机会"
                ],
                "layout": "literature",
                "image": "文献关系图谱",
                "notes": "系统梳理相关文献"
            }
        ],
        "business": [
            {
                "title": "执行摘要",
                "subtitle": "项目核心概要",
                "content": [
                    "• 项目概述：一句话描述项目核心价值",
                    "• 市场机会：目标市场规模和增长潜力",
                    "• 商业模式：清晰的盈利模式和收入来源",
                    "• 融资需求：本轮融资金额和用途"
                ],
                "layout": "executive",
                "image": "商业模式画布",
                "notes": "简洁有力地传达核心信息"
            },
            {
                "title": "市场分析",
                "subtitle": "市场规模与竞争格局",
                "content": [
                    "• 市场规模：TAM/SAM/SOM 市场规模分析",
                    "• 增长趋势：市场增长率和发展趋势",
                    "• 竞争格局：主要竞争对手分析",
                    "• 市场机会：未被满足的市场需求"
                ],
                "layout": "market",
                "image": "市场竞争格局图",
                "notes": "用数据支撑市场判断"
            }
        ]
    }
    
    return structures.get(style, structures["professional"])


def get_filler_content(style: str, index: int) -> List[str]:
    """获取补充内容"""
    return [
        f"• 要点一：第 {index} 部分的核心内容",
        f"• 要点二：详细的分析和说明",
        f"• 要点三：关键数据和案例支撑",
        f"• 要点四：总结和下一步计划"
    ]


def create_ppt_file(ppt_data: PPTData, output_path: str, template: str = "default") -> str:
    """创建高质量 PPT 文件"""
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt, Emu
        from pptx.dml.color import RGBColor
        from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
        from pptx.enum.shapes import MSO_SHAPE
    except ImportError:
        logger.error("[PPT] python-pptx 未安装")
        raise ImportError("请安装 python-pptx: pip install python-pptx")
    
    logger.info(f"[PPT] 创建文件: {output_path}")
    
    # 获取模板配置
    tmpl = PPT_TEMPLATES.get(template, PPT_TEMPLATES["default"])
    
    # 创建演示文稿 - 16:9 比例
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    
    # 颜色转换
    def hex_to_rgb(hex_color: str) -> RGBColor:
        hex_color = hex_color.lstrip('#')
        return RGBColor(int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16))
    
    primary = hex_to_rgb(tmpl["primary_color"])
    secondary = hex_to_rgb(tmpl["secondary_color"])
    accent = hex_to_rgb(tmpl["accent_color"])
    bg = hex_to_rgb(tmpl["bg_color"])
    text = hex_to_rgb(tmpl["text_color"])
    
    # 添加幻灯片
    for i, slide_data in enumerate(ppt_data.slides):
        # 选择布局
        if i == 0 or slide_data.layout == "cover":
            slide_layout = prs.slide_layouts[6]  # Blank
            create_cover_slide(prs, slide_layout, slide_data, tmpl, primary, secondary, bg)
        elif slide_data.layout == "toc":
            slide_layout = prs.slide_layouts[6]
            create_toc_slide(prs, slide_layout, slide_data, tmpl, primary, secondary, text, bg)
        elif slide_data.layout == "summary":
            slide_layout = prs.slide_layouts[6]
            create_summary_slide(prs, slide_layout, slide_data, tmpl, primary, secondary, text, bg)
        else:
            slide_layout = prs.slide_layouts[6]
            create_content_slide(prs, slide_layout, slide_data, tmpl, primary, secondary, accent, text, bg)
    
    # 保存文件
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output_path))
    
    logger.info(f"[PPT] 文件已保存: {output_path}")
    return str(output_path)


def create_cover_slide(prs, layout, data, tmpl, primary, secondary, bg):
    """创建封面幻灯片"""
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    
    slide = prs.slides.add_slide(layout)
    
    # 背景渐变
    background = slide.background
    fill = background.fill
    fill.gradient()
    fill.gradient_stops[0].color.rgb = primary
    fill.gradient_stops[1].color.rgb = secondary
    
    # 标题
    title_box = slide.shapes.add_textbox(Inches(1.5), Inches(2.2), Inches(10), Inches(2))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = data.title
    p.font.size = Pt(44)
    p.font.bold = True
    p.font.color.rgb = RGBColor(255, 255, 255)
    p.alignment = PP_ALIGN.CENTER
    
    # 副标题
    if data.subtitle:
        sub_box = slide.shapes.add_textbox(Inches(2), Inches(4.5), Inches(9), Inches(1))
        tf = sub_box.text_frame
        p = tf.paragraphs[0]
        p.text = data.subtitle
        p.font.size = Pt(18)
        p.font.color.rgb = RGBColor(255, 255, 255)
        p.alignment = PP_ALIGN.CENTER
    
    # 装饰线
    line = slide.shapes.add_shape(1, Inches(5.5), Inches(4.2), Inches(2), Inches(0.03))
    line.fill.solid()
    line.fill.fore_color.rgb = RGBColor(255, 255, 255)
    line.line.fill.background()


def create_toc_slide(prs, layout, data, tmpl, primary, secondary, text, bg):
    """创建目录幻灯片"""
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    
    slide = prs.slides.add_slide(layout)
    
    # 背景
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = bg
    
    # 标题
    title_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.5), Inches(4), Inches(1))
    tf = title_box.text_frame
    p = tf.paragraphs[0]
    p.text = "目录"
    p.font.size = Pt(32)
    p.font.bold = True
    p.font.color.rgb = primary
    
    # 装饰线
    line = slide.shapes.add_shape(1, Inches(0.8), Inches(1.4), Inches(1.5), Inches(0.04))
    line.fill.solid()
    line.fill.fore_color.rgb = primary
    
    # 目录项
    for i, item in enumerate(data.content[:6]):
        y = 2.0 + i * 0.8
        # 数字
        num_box = slide.shapes.add_textbox(Inches(1), Inches(y), Inches(0.8), Inches(0.6))
        tf = num_box.text_frame
        p = tf.paragraphs[0]
        p.text = f"{i+1:02d}"
        p.font.size = Pt(24)
        p.font.bold = True
        p.font.color.rgb = primary
        
        # 文字
        text_box = slide.shapes.add_textbox(Inches(2), Inches(y + 0.1), Inches(8), Inches(0.5))
        tf = text_box.text_frame
        p = tf.paragraphs[0]
        p.text = item
        p.font.size = Pt(18)
        p.font.color.rgb = text


def create_content_slide(prs, layout, data, tmpl, primary, secondary, accent, text, bg):
    """创建内容幻灯片"""
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    
    slide = prs.slides.add_slide(layout)
    
    # 背景
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = bg
    
    # 顶部装饰条
    top_bar = slide.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(0.08))
    top_bar.fill.solid()
    top_bar.fill.fore_color.rgb = primary
    top_bar.line.fill.background()
    
    # 标题
    title_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.4), Inches(10), Inches(0.8))
    tf = title_box.text_frame
    p = tf.paragraphs[0]
    p.text = data.title
    p.font.size = Pt(28)
    p.font.bold = True
    p.font.color.rgb = primary
    
    # 副标题
    if data.subtitle:
        sub_box = slide.shapes.add_textbox(Inches(0.8), Inches(1.1), Inches(10), Inches(0.5))
        tf = sub_box.text_frame
        p = tf.paragraphs[0]
        p.text = data.subtitle
        p.font.size = Pt(14)
        p.font.color.rgb = RGBColor(113, 128, 150)
    
    # 装饰线
    line = slide.shapes.add_shape(1, Inches(0.8), Inches(1.6), Inches(2), Inches(0.04))
    line.fill.solid()
    line.fill.fore_color.rgb = primary
    
    # 内容
    content_box = slide.shapes.add_textbox(Inches(0.8), Inches(2.0), Inches(11), Inches(5))
    tf = content_box.text_frame
    tf.word_wrap = True
    
    for i, line_text in enumerate(data.content):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = line_text
        p.font.size = Pt(18)
        p.font.color.rgb = text
        p.space_after = Pt(16)
        p.line_spacing = Pt(28)


def create_summary_slide(prs, layout, data, tmpl, primary, secondary, text, bg):
    """创建总结幻灯片"""
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    
    slide = prs.slides.add_slide(layout)
    
    # 背景渐变
    background = slide.background
    fill = background.fill
    fill.gradient()
    fill.gradient_stops[0].color.rgb = primary
    fill.gradient_stops[1].color.rgb = secondary
    
    # 标题
    title_box = slide.shapes.add_textbox(Inches(1), Inches(1.5), Inches(11), Inches(1))
    tf = title_box.text_frame
    p = tf.paragraphs[0]
    p.text = data.title
    p.font.size = Pt(36)
    p.font.bold = True
    p.font.color.rgb = RGBColor(255, 255, 255)
    p.alignment = PP_ALIGN.CENTER
    
    # 内容
    content_box = slide.shapes.add_textbox(Inches(2), Inches(3), Inches(9), Inches(3.5))
    tf = content_box.text_frame
    tf.word_wrap = True
    
    for i, line_text in enumerate(data.content):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = line_text
        p.font.size = Pt(20)
        p.font.color.rgb = RGBColor(255, 255, 255)
        p.space_after = Pt(20)
        p.alignment = PP_ALIGN.CENTER


def get_templates() -> dict:
    """获取可用模板列表"""
    return {k: v["name"] for k, v in PPT_TEMPLATES.items()}


def update_slide_content(ppt_data: PPTData, slide_index: int, updates: dict) -> PPTData:
    """更新幻灯片内容"""
    if not (0 <= slide_index < len(ppt_data.slides)):
        raise IndexError(f"Slide index {slide_index} out of range (0-{len(ppt_data.slides)-1})")

    slide = ppt_data.slides[slide_index]
    if "title" in updates:
        slide.title = updates["title"]
    if "content" in updates:
        slide.content = updates["content"]
    if "notes" in updates:
        slide.notes = updates["notes"]
    if "layout" in updates:
        slide.layout = updates["layout"]
    return ppt_data


def add_slide(ppt_data: PPTData, index: int, slide: SlideContent) -> PPTData:
    """添加幻灯片"""
    if index < 0:
        index = 0
    if index > len(ppt_data.slides):
        index = len(ppt_data.slides)
    ppt_data.slides.insert(index, slide)
    return ppt_data


def remove_slide(ppt_data: PPTData, index: int) -> PPTData:
    """删除幻灯片"""
    if not (0 <= index < len(ppt_data.slides)):
        raise IndexError(f"Slide index {index} out of range (0-{len(ppt_data.slides)-1})")
    ppt_data.slides.pop(index)
    return ppt_data


def reorder_slides(ppt_data: PPTData, new_order: List[int]) -> PPTData:
    """重新排序幻灯片"""
    if len(new_order) != len(ppt_data.slides):
        raise ValueError(f"Order length {len(new_order)} does not match slides count {len(ppt_data.slides)}")

    # 验证所有索引在有效范围内
    for i, idx in enumerate(new_order):
        if not (0 <= idx < len(ppt_data.slides)):
            raise IndexError(f"Index {idx} at position {i} out of range (0-{len(ppt_data.slides)-1})")

    ppt_data.slides = [ppt_data.slides[i] for i in new_order]
    return ppt_data
