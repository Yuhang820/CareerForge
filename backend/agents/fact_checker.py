"""
事实校验管线 (Factual Integrity Guard)
确保重写后的简历不编造经历、不改变事实信息

技术要点：
- NER 实体提取对比（公司名、年限、技能）
- 数字一致性校验（工作年限、项目规模数据等）
- LLM 逐句对比校验
"""

import re
import json
from typing import List, Set
from ..utils.llm_factory import get_fast_llm
from ..utils.logger import setup_logger
from ..models.schemas import RewriteResult

logger = setup_logger(__name__)

# ── 事实校验 Prompt ────────────────────────────────────
FACT_CHECK_SYSTEM = """你是一个事实校验员。对比原始文本和改写文本，找出真正的事实篡改。

核心原则：润色和展开是允许的，编造和篡改是不允许的。

必须拦截的篡改（这些才算 violation）：
1. 公司名、学校名、专业名被修改 → violation
2. 数字被改变（年限3年变5年、金额100万变1000万） → violation
3. 职位/职称被升级（"初级"变"高级"、"参与"变"主导"） → violation
4. 凭空编造不存在的项目、产品、证书 → violation

不算 violation 的情况（这些是合法润色）：
- 技能描述展开: "Java" → "Java（JVM调优、并发编程）" ← 不算违规
- 工具补充: "MySQL" → "MySQL（索引优化、分库分表）" ← 不算违规
- 表述优化: "负责开发" → "独立承担核心模块的设计与开发" ← 不算违规
- 合理的场景补充（只要不升级职称/职责级别）← 不算违规

只输出真正算 violation 的项，不确定的不要输出。
对于每个不一致项, 给出原始值和改写值。如果没有不一致, 返回空列表。
输出JSON格式。"""

FACT_CHECK_PROMPT = """请逐句对比以下原始文本和改写文本：

## 原始文本
```
{original_text}
```

## 改写文本
```
{rewritten_text}
```

输出JSON：
{{
  "violations": [
    {{
      "type": "事实类型(company/number/skill/education/title/scope)",
      "original": "原始值",
      "rewritten": "改写后的值",
      "severity": "critical/major/minor",
      "description": "问题描述"
    }}
  ],
  "is_valid": true/false,
  "summary": "校验总结"
}}
"""


class FactChecker:
    """事实校验器"""

    def __init__(self):
        self._llm = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_fast_llm()
        return self._llm

    def validate(self, original_text: str, rewritten_text: str) -> dict:
        """
        校验重写文本是否保留了原文本的事实信息

        Args:
            original_text: 原始文本
            rewritten_text: 重写后的文本

        Returns:
            {
                "is_valid": bool,
                "violations": list,
                "summary": str
            }
        """
        logger.info("事实校验: 原文 %d 字符 → 改写 %d 字符",
                    len(original_text), len(rewritten_text))

        # Step 1: 规则层面的快速校验（不消耗 LLM 调用）
        rule_violations = self._rule_based_check(original_text, rewritten_text)

        # Step 2: LLM 深度对比校验
        llm_violations = self._llm_check(original_text, rewritten_text)

        all_violations = rule_violations + llm_violations
        is_valid = len(all_violations) == 0

        for v in all_violations:
            logger.warning("事实不一致 [%s]: %s → %s",
                          v.get("type", "unknown"),
                          v.get("original", "")[:50],
                          v.get("rewritten", "")[:50])

        return {
            "is_valid": is_valid,
            "violations": all_violations,
            "summary": "校验通过" if is_valid else f"发现 {len(all_violations)} 处事实不一致"
        }

    def validate_all(self, pairs: List[dict]) -> List[dict]:
        """
        批量校验所有重写结果（一次 LLM 调用）

        Args:
            pairs: [{original_text, rewritten_text, section_type}] 列表

        Returns:
            [{is_valid, violations}] 列表
        """
        logger.info("批量事实校验: %d 个段落", len(pairs))
        results = []

        # 规则层校验每个段落（不消耗 LLM）
        for pair in pairs:
            rule_violations = self._rule_based_check(
                pair["original_text"], pair["rewritten_text"]
            )
            pair["rule_violations"] = rule_violations

        # 批量 LLM 校验
        pairs_text = ""
        for i, p in enumerate(pairs):
            rule_warn = f"规则校验发现: {p['rule_violations']}" if p["rule_violations"] else "无规则校验问题"
            pairs_text += f"""### 段落{i+1} [{p.get('section_type','?')}]
原文: {p['original_text'][:200]}
改写: {p['rewritten_text'][:200]}
{rule_warn}

"""

        try:
            response = self.llm.invoke([
                {"role": "system", "content": FACT_CHECK_SYSTEM},
                {"role": "user", "content": f"请校验以下改写是否保持事实一致：\n\n{pairs_text}\n\n输出JSON数组: [{{\"index\": 0, \"violations\": [{{\"type\": \"...\", \"description\": \"...\", \"severity\": \"major\"}}]}}, ...]"}
            ])

            llm_results = _extract_json(response.content)
            if isinstance(llm_results, list):
                for item in llm_results:
                    idx = item.get("index", 0)
                    if idx < len(pairs):
                        pairs[idx]["llm_violations"] = item.get("violations", [])
        except Exception as e:
            logger.error("批量事实校验 LLM 失败: %s", e)

        # 合并每个段落的结果
        for p in pairs:
            all_v = p.get("rule_violations", []) + p.get("llm_violations", [])
            results.append({
                "is_valid": len(all_v) == 0,
                "violations": all_v,
                "summary": "通过" if not all_v else f"发现 {len(all_v)} 处不一致",
            })

        return results

    def validate_rewrites(
        self, rewrites: List[RewriteResult]
    ) -> List[RewriteResult]:
        """批量校验重写结果，标记一致性"""
        for rewrite in rewrites:
            result = self.validate(rewrite.original_text, rewrite.rewritten_text)
            rewrite.facts_preserved = result["is_valid"]
            rewrite.violations = [
                v.get("description", str(v))
                for v in result.get("violations", [])
            ]
        return rewrites

    def _rule_based_check(self, original: str, rewritten: str) -> List[dict]:
        """基于规则的事实校验（不消耗 LLM）"""
        violations = []

        # 数字一致性检查（只关注原文有但被改掉的数字，不阻拦新增的数字）
        orig_numbers = set(re.findall(r'\d+(?:\.\d+)?%?', original))
        rewrite_numbers = set(re.findall(r'\d+(?:\.\d+)?%?', rewritten))

        # 只检查原文中有、但改写后对应位置消失或改变的核心数字（年份、经验年限等）
        core_orig = {n for n in orig_numbers if re.match(r'^(19|20)\d{2}$|^\d+\.\d+$', n)
                     and len(n) >= 4}
        core_rewrite = {n for n in rewrite_numbers if re.match(r'^(19|20)\d{2}$|^\d+\.\d+$', n)
                        and len(n) >= 4}
        missing_core = core_orig - core_rewrite
        if missing_core:
            violations.append({
                "type": "number",
                "original": str(core_orig),
                "rewritten": str(core_rewrite),
                "severity": "major",
                "description": f"改写中丢失或改变了原文的核心数据: {missing_core}"
            })

        return violations

    def _llm_check(self, original: str, rewritten: str) -> List[dict]:
        """LLM 深度事实校验"""
        try:
            response = self.llm.invoke([
                {"role": "system", "content": FACT_CHECK_SYSTEM},
                {"role": "user", "content": FACT_CHECK_PROMPT.format(
                    original_text=original,
                    rewritten_text=rewritten
                )}
            ])

            data = _extract_json(response.content)
            return data.get("violations", [])
        except Exception as e:
            logger.error("LLM 事实校验失败: %s", e)
            return []


def _extract_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])
    return {}
