"""
JD 分析 Agent
深度解析职位描述，构建结构化的岗位需求模型

技术要点：
- 不仅提取显性要求（硬技能、年限），还推断隐性要求（如"快速迭代" → 需要敏捷经验）
- 构建技能需求图谱的节点数据
"""

import json
from ..utils.llm_factory import get_standard_llm
from ..utils.logger import setup_logger
from ..models.schemas import JobRequirements

logger = setup_logger(__name__)

JD_ANALYZE_SYSTEM = """你是一位资深的招聘专家和技术面试官。你的任务是将职位描述(JD)深度解析为结构化的岗位需求模型。

分析维度：
1. **硬技能 (hard_skills)**: 明确提到的技术栈、工具、编程语言
2. **软技能 (soft_skills)**: 沟通、领导力、团队协作等
3. **经验要求 (experience_years)**: 提取或推断工作年限要求
4. **学历要求 (education_required)**: 明确的或隐含的学历要求
5. **岗位职责 (responsibilities)**: 核心工作内容
6. **隐性要求 (implicit_requirements)**: 从JD的语气、描述中推断的未明文要求
   - 例如："快速迭代" → 可能要求敏捷开发经验
   - "从0到1" → 需要项目架构能力
   - "海量数据" → 需要分布式系统经验
7. **关键词 (keywords)**: ATS系统可能筛选的关键词，用于简历匹配

输出严格的JSON格式。"""

JD_ANALYZE_PROMPT = """请分析以下职位描述：

{job_description}

目标公司: {target_company}

请输出JSON：
{{
  "title": "岗位名称",
  "company": "公司名称（如有）",
  "hard_skills": ["技术技能列表"],
  "soft_skills": ["软技能列表"],
  "experience_years": 数字或null,
  "education_required": "学历要求或null",
  "responsibilities": ["核心职责列表"],
  "implicit_requirements": ["推断的隐性要求"],
  "keywords": ["ATS关键词"]
}}
"""


def analyze_job_description(
    job_description: str,
    target_company: str = ""
) -> JobRequirements:
    """
    深度分析职位描述

    Args:
        job_description: 原始 JD 文本
        target_company: 目标公司名（可选，用于个性化分析）

    Returns:
        JobRequirements 结构化岗位需求
    """
    logger.info("开始分析 JD, 目标公司: %s", target_company or "未指定")

    llm = get_standard_llm(temperature=0.2, max_tokens=2048)

    response = llm.invoke([
        {"role": "system", "content": JD_ANALYZE_SYSTEM},
        {"role": "user", "content": JD_ANALYZE_PROMPT.format(
            job_description=job_description,
            target_company=target_company or "未指定"
        )}
    ])

    # 解析
    try:
        data = _extract_json(response.content)
    except json.JSONDecodeError as e:
        logger.error("JD JSON 解析失败: %s", e)
        raise ValueError(f"JD 解析失败: {e}")

    # 兜底：title 为空则用默认值
    if not data.get("title"):
        data["title"] = target_company + "岗位" if target_company else "目标岗位"

    try:
        result = JobRequirements(**data)
    except Exception as e:
        logger.error("JobRequirements 校验失败，使用兜底: %s", e)
        result = JobRequirements(title=data.get("title", "目标岗位"))
    logger.info("JD 分析完成: %d 硬技能, %d 软技能, %d 隐性要求",
                len(result.hard_skills), len(result.soft_skills),
                len(result.implicit_requirements))
    return result


def _extract_json(text: str) -> dict:
    """从 LLM 输出中提取 JSON"""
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
        return json.loads(text[start:end].strip())
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])
    raise json.JSONDecodeError("无法从文本中提取 JSON", text, 0)
