"""
简历解析 Agent
对上传的原始简历进行结构化解析，提取实体信息

技术要点：
- 使用 LLM 做版面感知的结构化提取
- 输出严格遵循 Pydantic Schema
- 实体提取用于后续事实校验
"""

import json
from typing import List, Dict
from ..utils.llm_factory import get_fast_llm
from ..utils.logger import setup_logger
from ..models.schemas import ResumeSection, StructuredResume

logger = setup_logger(__name__)

# ── Prompt 模板 ─────────────────────────────────────────
RESUME_PARSE_SYSTEM = """你是一位资深的简历解析专家。你的任务是将原始简历文本解析为结构化的JSON格式。

解析规则：
1. 识别并分类每个段落（personal_info / summary / experience / education / skills / projects / certifications / other）
2. 保留原文的完整内容，不要改写或总结
3. 提取关键实体：公司名、技能、年限、学历、职称
4. 如果某个段落类型不存在，对应数组留空

输出严格的JSON格式，不要输出任何其他内容。"""

RESUME_PARSE_PROMPT = """请解析以下简历文本：

{resume_text}

请输出如下JSON结构：
{{
  "sections": [
    {{
      "section_type": "段落类型(英文)",
      "title": "段落标题",
      "content": "原文内容"
    }}
  ],
  "entities": {{
    "companies": ["公司名列表"],
    "skills": ["技能列表"],
    "years": ["工作年限相关数字"],
    "education": ["学历信息"],
    "titles": ["职位/职称"],
    "technical_keywords": ["技术关键词"]
  }}
}}
"""


def parse_resume(resume_text: str) -> StructuredResume:
    """
    将原始简历文本解析为结构化对象

    Args:
        resume_text: 原始简历文本（支持中英文混合）

    Returns:
        StructuredResume 对象
    """
    logger.info("开始解析简历，文本长度: %d 字符", len(resume_text))

    llm = get_fast_llm(max_tokens=4096)

    response = llm.invoke([
        {"role": "system", "content": RESUME_PARSE_SYSTEM},
        {"role": "user", "content": RESUME_PARSE_PROMPT.format(resume_text=resume_text)}
    ])

    # 解析 LLM 输出的 JSON
    try:
        data = _extract_json(response.content)
    except json.JSONDecodeError as e:
        logger.error("JSON 解析失败: %s", e)
        raise ValueError(f"简历解析失败，LLM 输出格式异常: {e}")

    sections = [
        ResumeSection(**s) for s in data.get("sections", [])
    ]
    entities = data.get("entities", {})

    result = StructuredResume(
        raw_text=resume_text,
        sections=sections,
        entities=entities,
        metadata={"parser_version": "1.0"}
    )

    logger.info("解析完成: %d 个段落, %d 类实体",
                len(sections), len(entities))
    return result


def _extract_json(text: str) -> dict:
    """从 LLM 输出中稳健提取 JSON"""
    # 尝试直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试提取 ```json ... ``` 代码块
    if "```json" in text:
        start = text.index("```json") + 7
        end = text.index("```", start)
        return json.loads(text[start:end].strip())
    if "```" in text:
        start = text.index("```") + 3
        end = text.index("```", start)
        return json.loads(text[start:end].strip())

    # 尝试提取 { ... }
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])

    raise json.JSONDecodeError("无法从文本中提取 JSON", text, 0)
