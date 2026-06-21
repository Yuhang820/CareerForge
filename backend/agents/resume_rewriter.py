"""
简历重写 Agent
基于差距分析结果，对简历段落进行精准优化重写

技术要点：
- Constrained Generation：在保留事实的基础上优化表达
- 重写策略分类：关键词优化 / STAR重构 / 量化成果 / 表达润色
- 每次重写后必须经过 FactChecker 校验
"""

import json
from typing import List, Optional
from ..utils.llm_factory import get_creative_llm
from ..utils.logger import setup_logger
from ..models.schemas import GapItem, RewriteResult

logger = setup_logger(__name__)

REWRITE_SYSTEM = """你是一位专业的简历写作专家，擅长用STAR法则（Situation-Task-Action-Result）和量化表达
来优化简历内容。

核心原则：
1. **事实保真**: 绝不能编造任何经历、数字、技能。只能优化已有内容的表达方式。
2. **STAR法则**: 项目经验用"Situation → Task → Action → Result"结构重构
3. **量化优先**: 将模糊描述转化为可量化的表达（但数字必须基于原文推断或保留）
4. **关键词对齐**: 优先使用JD中的行业术语和关键词
5. **简洁有力**: 去掉冗余表达，用强动词开头
6. **原文语言一致**: 改写后的简历与原简历使用语言完全一致

改写策略对照：
- KEYWORD_ALIGN: 替换术语使其对齐JD关键词，不改变含义
- STAR_RESTRUCTURE: 用STAR法则重构项目描述
- QUANTIFY: 添加/优化量化数据表达
- POLISH: 语言润色，提升专业度
- CONSOLIDATE: 合并冗余内容

对每个改写项，输出：
- original_text: 原始文本
- rewritten_text: 改写后文本
- changes_summary: 改动说明（给用户看的）"""

REWRITE_PROMPT = """请根据以下差距项重写简历相关段落。

## 原始简历段落
```
{section_content}
```

## 需要改进的差距项
{gaps_text}

## 目标岗位关键词
{keywords}

## RAG最佳实践参考
{rag_context}

请输出JSON数组（每个差距项对应一个重写结果）：
[
  {{
    "section_type": "{section_type}",
    "original_text": "原文",
    "rewritten_text": "改写后文本",
    "changes_summary": "改动说明"
  }}
]
"""


def rewrite_sections(
    section_content: str,
    section_type: str,
    gaps: List[GapItem],
    keywords: List[str],
    rag_context: List[str],
) -> List[RewriteResult]:
    """
    根据差距项重写简历段落

    Args:
        section_content: 需要重写的原始段落内容
        section_type: 段落类型
        gaps: 该段落的差距项
        keywords: JD 关键词
        rag_context: RAG 知识上下文

    Returns:
        重写结果列表
    """
    logger.info("开始重写 [%s], %d 个差距项", section_type, len(gaps))

    llm = get_creative_llm(max_tokens=4096)

    # 格式化差距项
    gaps_text = "\n".join(
        f"- [{g.severity}] {g.dimension}: {g.description}\n  建议: {g.suggestion}"
        for g in gaps
    )

    rag_text = "\n".join(rag_context[:5]) if rag_context else "无"

    response = llm.invoke([
        {"role": "system", "content": REWRITE_SYSTEM},
        {"role": "user", "content": REWRITE_PROMPT.format(
            section_content=section_content,
            section_type=section_type,
            gaps_text=gaps_text,
            keywords=", ".join(keywords),
            rag_context=rag_text
        )}
    ])

    try:
        data = _extract_json(response.content)
    except json.JSONDecodeError:
        logger.error("重写输出 JSON 解析失败")
        return []

    results = []
    for item in data if isinstance(data, list) else [data]:
        results.append(RewriteResult(
            section_type=section_type,
            original_text=item.get("original_text", ""),
            rewritten_text=item.get("rewritten_text", ""),
            changes_summary=item.get("changes_summary", ""),
        ))

    logger.info("重写完成: %d 个段落", len(results))
    return results


def rewrite_all_sections(
    sections: List[dict],
    keywords: List[str],
    rag_context: List[str],
) -> List[dict]:
    """
    批量重写所有段落（一次 LLM 调用）

    Args:
        sections: [{section_type, content, gaps}] — 所有待重写的段落
        keywords: JD 关键词
        rag_context: RAG 知识上下文
    """
    logger.info("批量重写: %d 个段落", len(sections))

    sections_text = ""
    for i, sec in enumerate(sections):
        gaps_str = "\n".join(
            f"  [{g.get('severity','?')}] {g.get('dimension','?')}: {g.get('description','')[:100]}"
            for g in sec.get("gaps", [])
        )
        sections_text += f"""### 段落{i+1} [{sec.get('section_type', '?')}]
原文: {sec.get('content', '')[:300]}
差距:
{gaps_str}

"""

    prompt = f"""请批量改写以下简历段落，严格按照约束原则保持事实一致。

## 段落列表
{sections_text}

## 目标关键词
{', '.join(keywords[:15]) if keywords else '无'}

## 最佳实践
{' | '.join(rag_context[:3]) if rag_context else '无'}

请输出JSON数组，每段一个对象：
[
  {{
    "section_index": 0, "section_type": "段落类型",
    "original_text": "原文", "rewritten_text": "改写后文本",
    "changes_summary": "一句话改动说明"
  }},
  ...
]"""

    llm = get_creative_llm(max_tokens=8192)
    response = llm.invoke([
        {"role": "system", "content": REWRITE_SYSTEM},
        {"role": "user", "content": prompt}
    ])

    try:
        data = _extract_json(response.content)
        results = []
        for item in data if isinstance(data, list) else data.get("rewrites", [data]):
            results.append({
                "section_type": item.get("section_type", "?"),
                "original_text": item.get("original_text", ""),
                "rewritten_text": item.get("rewritten_text", ""),
                "changes_summary": item.get("changes_summary", ""),
            })
        logger.info("批量重写完成: %d -> %d 个段落", len(sections), len(results))
        return results
    except Exception as e:
        logger.error("批量重写解析失败: %s", e)
        return []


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
    start = text.find("[")
    end = text.rfind("]") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])
    raise json.JSONDecodeError("无法提取 JSON", text, 0)
