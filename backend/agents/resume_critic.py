"""
简历评审 Agent
基于 JD 需求与 RAG 知识上下文，对简历进行多维度差距分析

技术要点：
- Chain-of-Thought 推理：先分析维度，再逐项对比，最后汇总
- 多维度评分：技能匹配、经验匹配、项目亮点、关键词覆盖、格式结构
- 输出可执行的改进建议
"""

import json
from typing import List
from ..utils.llm_factory import get_standard_llm
from ..utils.logger import setup_logger
from ..models.schemas import (
    StructuredResume, JobRequirements, GapAnalysis, GapItem
)

logger = setup_logger(__name__)

CRITIC_SYSTEM = """你是一位资深的职业顾问和简历优化专家。你的任务是对比简历和岗位需求，
进行多维度差距分析，给出具体可操作的改进建议。

评分维度（每个维度0-100分）：
1. **技能匹配度 (skills_match)**: 简历中的技能与JD要求的匹配程度
2. **经验匹配度 (experience_match)**: 工作经验的年限和领域匹配
3. **项目亮点 (project_highlight)**: 项目描述是否使用STAR法则、量化成果
4. **关键词覆盖 (keyword_coverage)**: ATS系统关键词的覆盖程度
5. **结构与表达 (structure_quality)**: 简历的结构、语言专业度

差距严重级别：
- critical: 关键缺失（如缺少JD要求的核心技术）
- major: 重要不足（如项目描述缺乏量化）
- minor: 小改进点（如措辞优化）
- suggestion: 锦上添花

在分析中参考提供的RAG知识上下文（行业最佳实践等）。

请输出严格的JSON格式。"""

CRITIC_PROMPT = """请对以下简历与岗位需求进行差距分析。

## 结构化简历
{resume_json}

## 岗位需求
{job_json}

## RAG知识上下文（行业最佳实践参考）
{rag_context}

请输出JSON：
{{
  "overall_score": 数字0-100,
  "dimension_scores": {{
    "skills_match": 数字,
    "experience_match": 数字,
    "project_highlight": 数字,
    "keyword_coverage": 数字,
    "structure_quality": 数字
  }},
  "gaps": [
    {{
      "dimension": "维度名称",
      "severity": "critical/major/minor/suggestion",
      "description": "具体的差距描述",
      "original_text": "简历中的原文（如有）",
      "suggestion": "具体的改进建议"
    }}
  ],
  "strengths": ["简历亮点1", "亮点2"],
  "summary": "整体评估总结（2-3句话）"
}}
"""


def critique_resume(
    resume: StructuredResume,
    job_requirements: JobRequirements,
    rag_context: List[str],
) -> GapAnalysis:
    """
    多维度简历差距分析

    Args:
        resume: 结构化简历
        job_requirements: 岗位需求
        rag_context: RAG 检索到的知识上下文
    """
    logger.info("开始简历差距分析: %d 个段落, %d 项技能要求",
                len(resume.sections), len(job_requirements.hard_skills))

    llm = get_standard_llm(temperature=0.2, max_tokens=4096)

    # 格式化输入
    resume_json = json.dumps({
        "sections": [
            {"type": s.section_type, "title": s.title, "content": s.content}
            for s in resume.sections
        ],
        "entities": resume.entities
    }, ensure_ascii=False, indent=2)

    job_json = json.dumps(job_requirements.model_dump(), ensure_ascii=False, indent=2)

    rag_text = "\n---\n".join(rag_context[:10]) if rag_context else "（无RAG上下文）"

    response = llm.invoke([
        {"role": "system", "content": CRITIC_SYSTEM},
        {"role": "user", "content": CRITIC_PROMPT.format(
            resume_json=resume_json,
            job_json=job_json,
            rag_context=rag_text
        )}
    ])

    data = _extract_json(response.content)

    gap_items = [
        GapItem(**g) for g in data.get("gaps", [])
    ]

    result = GapAnalysis(
        overall_score=data.get("overall_score", 0),
        dimension_scores=data.get("dimension_scores", {}),
        gaps=gap_items,
        strengths=data.get("strengths", []),
        summary=data.get("summary", "")
    )

    logger.info("差距分析完成: 总评分 %.1f, %d 个差距项",
                result.overall_score, len(result.gaps))
    return result


def _extract_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    if "```json" in text:
        start = text.index("```json") + 7
        end = text.index("```", start)
        return json.loads(text[start:end].strip())
    if "```" in text:
        start = text.index("```") + 3
        end = text.index("```", start)
        try:
            return json.loads(text[start:end].strip())
        except json.JSONDecodeError:
            pass
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])
    raise json.JSONDecodeError("无法从文本中提取 JSON", text, 0)
