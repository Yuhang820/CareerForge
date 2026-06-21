"""
面试诊断报告 Agent
汇总整个面试会话的表现，生成深度诊断报告

技术要点：
- 多维度趋势分析：各维度分数变化趋势
- 难度适应性分析：用户在不同难度下的表现
- 个性化改进建议 + 推荐学习资源
- 雷达图数据生成（前端可视化用）
"""

import json
from typing import List, Dict
from ..utils.llm_factory import get_standard_llm
from ..utils.logger import setup_logger
from ..models.schemas import DiagnosticReport, AnswerEvaluation
from ..utils.config import ELO_INITIAL_RATING

logger = setup_logger(__name__)

DIAGNOSTIC_SYSTEM = """你是一位资深的职业发展顾问。基于候选人在模拟面试中的完整表现，
生成一份专业、客观、有建设性的面试诊断报告。

报告要求：
1. 客观评价：基于数据，不主观臆断
2. 建设性：指出不足的同时给出具体的改进方法
3. 可操作：每条改进建议都要有明确的行动步骤
4. 个性化：结合岗位要求和候选人特点给出针对性建议
5. 激励性：在指出问题的同时肯定优点，保持候选人信心"""

DIAGNOSTIC_PROMPT = """请基于以下面试数据生成诊断报告。

## 面试概况
- 岗位: {job_title}
- 公司: {company}
- 总题数: {total_questions}
- 最终 ELO 评分: {elo_rating}

## 逐题表现
{answer_details}

## 各维度平均分
{dimension_averages}

## 各难度表现
{difficulty_performance}

请输出JSON：
{{
  "session_id": "{session_id}",
  "overall_score": 数字(基于ELO转换),
  "dimension_analysis": {{
    "technical_knowledge": {{"score": 数字, "trend": "improving/stable/declining", "comment": "分析"}},
    "communication": {{"score": 数字, "trend": "improving/stable/declining", "comment": "分析"}},
    "structured_thinking": {{"score": 数字, "trend": "improving/stable/declining", "comment": "分析"}},
    "depth_of_experience": {{"score": 数字, "trend": "improving/stable/declining", "comment": "分析"}},
    "stress_handling": {{"score": 数字, "trend": "improving/stable/declining", "comment": "分析"}}
  }},
  "difficulty_progression": 原始数据原样返回,
  "strengths_summary": ["核心优势1", "优势2"],
  "improvement_areas": [
    {{"area": "领域", "current_level": "当前水平", "target_level": "目标水平", "action_items": ["步骤1", "步骤2"]}}
  ],
  "recommended_resources": [
    {{"type": "书籍/课程/项目", "title": "资源名", "reason": "推荐理由", "url": "链接(可选)"}}
  ],
  "elo_rating": {elo_rating}
}}
"""


class DiagnosticAgent:
    """面试诊断报告生成器"""

    def __init__(self):
        self._llm = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_standard_llm(temperature=0.3, max_tokens=4096)
        return self._llm

    def generate_report(
        self,
        session_id: str,
        job_title: str,
        company: str,
        answer_history: List[Dict],
        final_elo: float,
    ) -> DiagnosticReport:
        """
        生成面试诊断报告

        Args:
            session_id: 会话 ID
            job_title: 岗位名称
            company: 公司名称
            answer_history: 完整作答历史
            final_elo: 最终 ELO 评分
        """
        logger.info("生成面试诊断报告: %s", session_id)

        # ── 数据聚合 ──────────────────────────────────
        total_questions = len(answer_history)
        dimension_scores = self._aggregate_dimensions(answer_history)
        difficulty_perf = self._analyze_difficulty_performance(answer_history)

        # 格式化逐题表现
        answer_details = ""
        for i, a in enumerate(answer_history):
            q_text = a.get("question", {}).get("question_text", "")[:80]
            score = a.get("evaluation", {}).get("overall_score", 0)
            difficulty = a.get("question", {}).get("difficulty", "L2")
            answer_details += (
                f"题{i+1} [{difficulty}]: {q_text}... 得分: {score}\n"
            )

        dim_avg = {k: round(sum(v)/len(v), 1) for k, v in dimension_scores.items()}

        response = self.llm.invoke([
            {"role": "system", "content": DIAGNOSTIC_SYSTEM},
            {"role": "user", "content": DIAGNOSTIC_PROMPT.format(
                session_id=session_id,
                job_title=job_title,
                company=company,
                total_questions=total_questions,
                elo_rating=final_elo,
                answer_details=answer_details,
                dimension_averages=json.dumps(dim_avg, ensure_ascii=False),
                difficulty_performance=json.dumps(difficulty_perf, ensure_ascii=False),
            )}
        ])

        try:
            data = _extract_json(response.content)
        except json.JSONDecodeError:
            logger.error("诊断报告 JSON 解析失败")
            data = self._fallback_report(session_id, final_elo, total_questions)

        # 补充计算出的数据
        data["difficulty_progression"] = difficulty_perf
        data["total_questions"] = total_questions
        data["elo_rating"] = final_elo

        return DiagnosticReport(
            session_id=session_id,
            total_questions=total_questions,
            overall_score=data.get("overall_score", 50),
            dimension_analysis=data.get("dimension_analysis", {}),
            difficulty_progression=data.get("difficulty_progression", []),
            strengths_summary=data.get("strengths_summary", []),
            improvement_areas=data.get("improvement_areas", []),
            recommended_resources=data.get("recommended_resources", []),
            elo_rating=final_elo,
            generated_at="",
        )

    def _aggregate_dimensions(self, history: List[Dict]) -> Dict[str, List[float]]:
        """聚合各维度分数"""
        dims = {}
        for a in history:
            scores = a.get("evaluation", {}).get("scores", {})
            for dim, score in scores.items():
                if dim not in dims:
                    dims[dim] = []
                dims[dim].append(score)
        return dims

    def _analyze_difficulty_performance(
        self, history: List[Dict]
    ) -> List[Dict]:
        """分析不同难度下的表现"""
        result = []
        for i, a in enumerate(history):
            result.append({
                "question_index": i + 1,
                "difficulty": a.get("question", {}).get("difficulty", "L2"),
                "score": a.get("evaluation", {}).get("overall_score", 0),
            })
        return result

    def _fallback_report(
        self, session_id: str, elo: float, total: int
    ) -> dict:
        """兜底报告"""
        return {
            "session_id": session_id,
            "overall_score": round(elo / 20, 1),  # ELO → 百分制
            "dimension_analysis": {},
            "strengths_summary": ["完成了模拟面试"],
            "improvement_areas": [],
            "recommended_resources": [],
        }


def _extract_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    if "```json" in text:
        start = text.index("```json") + 7
        end = text.index("```", start)
        return json.loads(text[start:end].strip())
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])
    return {}
