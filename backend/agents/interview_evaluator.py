"""
面试评估 Agent (LLM-as-Judge)
对候选人的作答进行多维度 Rubric 评分

技术要点：
- 多维度评估：内容相关性、知识深度、表达清晰度、STAR结构、语言流利度
- 追问策略：识别作答中的薄弱点，生成针对性追问
- 偏见检测：评估中检测常见的评估偏见（光环效应、近因效应等）
"""

import json
from typing import Dict, List, Optional
from ..utils.llm_factory import get_standard_llm
from ..utils.logger import setup_logger
from ..models.schemas import (
    InterviewQuestion, AnswerEvaluation, QuestionType
)

logger = setup_logger(__name__)

EVALUATOR_SYSTEM = """你是一位经验丰富且公正的面试官。你需要对候选人的面试作答进行多维度评分。

评分维度（各100分）：
1. **content_relevance (内容相关性 30%)**: 是否准确回应了问题核心，无偏题
2. **knowledge_depth (知识深度 25%)**: 是否展现出扎实的技术功底或深刻见解
3. **clarity (表达清晰 20%)**: 逻辑是否清晰，是否结构化表达
4. **star_structure (STAR结构 15%)**: 行为问题是否用了Situation-Task-Action-Result
5. **communication (沟通能力 10%)**: 语言表达流畅度，是否突出关键点

评分标准：
- 90-100: 优秀 — 超出预期，展现深度思考和独特见解
- 75-89: 良好 — 全面回答了问题，有一定深度
- 60-74: 一般 — 基本回答了问题，但缺乏深度或细节
- 40-59: 需要改进 — 回答不完整或存在明显错误
- 0-39: 较差 — 未能有效回答问题

评估原则：
- 客观公正，不受候选人之前表现影响
- 关注实质内容而非表述形式
- 对于技术问题，关注技术理解的准确性
- 对于行为问题，关注具体的事例和可量化的结果

请输出严格的JSON格式。"""

EVALUATOR_PROMPT = """请评估以下面试作答。

## 面试问题
类型: {question_type}
难度: {difficulty}
问题: {question_text}

## 候选人作答
{answer_text}

## 参考答案要点
{expected_topics}

## 评分标准
{evaluation_rubric}

请输出JSON：
{{
  "question_id": "{question_id}",
  "scores": {{
    "content_relevance": 数字0-100,
    "knowledge_depth": 数字0-100,
    "clarity": 数字0-100,
    "star_structure": 数字0-100,
    "communication": 数字0-100
  }},
  "overall_score": 数字0-100 (加权: 内容30% + 知识25% + 清晰20% + STAR15% + 沟通10%),
  "strengths": ["优点1", "优点2"],
  "weaknesses": ["不足1", "不足2"],
  "feedback": "给候选人的建设性反馈(1-2句话)",
  "model_answer_outline": "参考答案大纲(选填)"
}}
"""


class InterviewEvaluator:
    """面试作答评估器 (LLM-as-Judge)"""

    def __init__(self):
        self._llm = None
        self._bias_detector = BiasDetector()

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_standard_llm(temperature=0.1, max_tokens=2048)
        return self._llm

    def evaluate(
        self,
        question: InterviewQuestion,
        answer_text: str,
        answer_history: Optional[List[Dict]] = None,
    ) -> AnswerEvaluation:
        """
        评估单次作答

        Args:
            question: 当前问题
            answer_text: 候选人作答文本
            answer_history: 历史作答（用于一致性检测）
        """
        logger.info("评估作答: %s, 答案长度 %d 字符",
                    question.question_id, len(answer_text))

        response = self.llm.invoke([
            {"role": "system", "content": EVALUATOR_SYSTEM},
            {"role": "user", "content": EVALUATOR_PROMPT.format(
                question_id=question.question_id,
                question_type=question.question_type.value,
                difficulty=question.difficulty.value,
                question_text=question.question_text,
                answer_text=answer_text,
                expected_topics=", ".join(question.expected_topics),
                evaluation_rubric=json.dumps(
                    question.evaluation_rubric, ensure_ascii=False
                ),
            )}
        ])

        try:
            data = _extract_json(response.content)
            # 计算加权总分
            data["overall_score"] = self._calculate_weighted_score(data.get("scores", {}))
        except (json.JSONDecodeError, ValueError) as e:
            logger.error("评估 JSON 解析失败: %s", e)
            data = {
                "question_id": question.question_id,
                "scores": {},
                "overall_score": 50,
                "strengths": [],
                "weaknesses": ["评估系统异常"],
                "feedback": "评估过程中出现错误，请重试",
            }

        # 偏见检测
        if answer_history:
            bias_warnings = self._bias_detector.check(
                data["overall_score"], answer_history
            )
            if bias_warnings:
                logger.warning("检测到潜在评估偏见: %s", bias_warnings)

        return AnswerEvaluation(
            question_id=data.get("question_id", question.question_id),
            scores=data.get("scores", {}),
            overall_score=data.get("overall_score", 50),
            strengths=data.get("strengths", []),
            weaknesses=data.get("weaknesses", []),
            feedback=data.get("feedback", ""),
            model_answer_outline=data.get("model_answer_outline"),
        )

    def _calculate_weighted_score(self, scores: Dict[str, float]) -> float:
        """加权计算总分"""
        weights = {
            "content_relevance": 0.30,
            "knowledge_depth": 0.25,
            "clarity": 0.20,
            "star_structure": 0.15,
            "communication": 0.10,
        }
        total = sum(scores.get(k, 0) * w for k, w in weights.items())
        return round(total, 1)

    def determine_follow_up(
        self, evaluation: AnswerEvaluation
    ) -> Optional[str]:
        """根据评估结果决定是否需要追问"""
        if evaluation.overall_score < 60:
            return "候选人在此问题上表现不佳，建议追问以确认是否是知识盲区"
        if evaluation.overall_score < 75 and evaluation.weaknesses:
            return f"可以追问: {evaluation.weaknesses[0]}"
        return None


class BiasDetector:
    """评估偏见检测器"""

    def check(self, current_score: float, history: List[Dict]) -> List[str]:
        """检测评分中可能存在的偏见"""
        warnings = []

        # 取最近3次评分
        recent_scores = [
            h.get("evaluation", {}).get("overall_score", 0)
            for h in history[-3:]
            if isinstance(h.get("evaluation"), dict)
        ]

        if not recent_scores:
            return warnings

        avg = sum(recent_scores) / len(recent_scores)

        # 光环效应检测：当前分与前3次平均分差异过大
        if abs(current_score - avg) > 25:
            warnings.append(
                f"评分波动较大 (当前: {current_score}, 近3次均分: {avg:.1f})，"
                "可能存在光环效应或近因效应"
            )

        return warnings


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
    raise json.JSONDecodeError("无法提取 JSON", text, 0)
