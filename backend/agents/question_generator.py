"""
面试问题生成 Agent
基于岗位需求、用户简历和面试历史，自适应生成面试问题

技术要点：
- 难度自适应 (Elo-based): 根据用户历史表现调整难度
- 多类型覆盖: 技术/行为/系统设计/项目深挖
- 个性化出题: 结合简历项目经历做针对性提问
- 猎杀弱点: 针对评估中发现的薄弱领域重点出题
"""

import json
import uuid
from typing import List, Optional, Dict
from ..utils.llm_factory import get_standard_llm, get_creative_llm
from ..utils.logger import setup_logger
from ..models.schemas import (
    InterviewQuestion, JobRequirements, DifficultyLevel, QuestionType
)
from ..rag.retriever import HybridRetriever

logger = setup_logger(__name__)

# ── ELO 难度映射 ────────────────────────────────────────
ELO_DIFFICULTY_MAP = {
    range(0, 1300): DifficultyLevel.L1,
    range(1300, 1450): DifficultyLevel.L2,
    range(1450, 1600): DifficultyLevel.L3,
    range(1600, 1800): DifficultyLevel.L4,
    range(1800, 9999): DifficultyLevel.L5,
}


def elo_to_difficulty(elo_rating: float) -> DifficultyLevel:
    """将 ELO 分数映射到难度等级"""
    for score_range, level in ELO_DIFFICULTY_MAP.items():
        if int(elo_rating) in score_range:
            return level
    return DifficultyLevel.L2


# ── 问题生成 Prompt ────────────────────────────────────
QUESTION_GEN_SYSTEM = """你是一位资深的面试官，在顶级科技公司有10年以上的面试经验。
根据岗位需求和候选人的简历背景，生成高质量的面试问题。

出题原则：
1. **难度匹配**: 严格使用指定的难度等级
2. **个性化**: 优先针对简历中的项目经历和技术栈出题
3. **STAR行为面试**: 行为问题要引导候选人用STAR法则作答
4. **渐进式追问**: 每个问题准备2-3个追问点
5. **覆盖薄弱点**: 重点考察候选人之前表现不佳的领域
6. **开放性**: 避免"Yes/No"问题，引导候选人展示思考过程

难度参考：
- L1 基础知识：八股文式问题，覆盖核心概念
- L2 项目深挖：针对具体项目经验深入追问
- L3 系统设计：中等复杂度的系统设计题
- L4 架构决策：技术选型、权衡分析
- L5 技术视野：前沿技术理解、创新能力

请输出JSON格式（单个问题对象，不是数组）。"""

QUESTION_GEN_PROMPT = """请生成一个面试问题。

## 岗位信息
- 岗位: {job_title}
- 公司: {company}
- 关键技术栈: {tech_stack}
- 核心职责: {responsibilities}

## 候选人背景
{resume_context}

## 面试进展
- 当前题号: {question_index}/{total_questions}
- 当前难度等级: {difficulty}
- 已问过的问题类型: {asked_types}
- 需要重点考察的薄弱领域: {weak_areas}
- 面试风格: {interview_style}

## 已问过的问题（避免重复）
{previous_questions}

请输出JSON：
{{
  "question_id": "{question_id}",
  "question_text": "完整的问题文本",
  "question_type": "technical/behavioral/system_design/project",
  "difficulty": "{difficulty}",
  "expected_topics": ["应该覆盖的知识点"],
  "evaluation_rubric": {{
    "excellent": "优秀作答标准",
    "good": "良好作答标准",
    "needs_improvement": "需要改进的标准"
  }},
  "follow_up_hints": ["追问1", "追问2"]
}}
"""


class QuestionGenerator:
    """自适应面试问题生成器"""

    def __init__(self):
        self.retriever = HybridRetriever()
        self._llm = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_creative_llm(max_tokens=2048)
        return self._llm
    #todo 核心逻辑
    def generate(
        self,
        job_requirements: JobRequirements,
        question_index: int,
        total_questions: int,
        elo_rating: float,
        answer_history: List[Dict],
        resume_context: str = "",
        weak_areas: List[str] = None,
        previous_questions: List[InterviewQuestion] = None,
    ) -> InterviewQuestion:
        """
        生成下一个面试问题

        Args:
            job_requirements: 岗位需求
            question_index: 当前题号 (从0开始)
            total_questions: 总题数
            elo_rating: 当前 ELO 评分
            answer_history: 作答历史
            resume_context: 简历上下文
            weak_areas: 需要重点考察的薄弱领域
            previous_questions: 已问过的问题
        """
        difficulty = elo_to_difficulty(elo_rating)
        question_id = f"q_{uuid.uuid4().hex[:12]}"

        # 统计已问过的问题类型
        asked_types = set()
        prev_q_texts = ""
        if previous_questions:
            for pq in previous_questions:
                asked_types.add(pq.question_type.value)
                prev_q_texts += f"- [{pq.question_type.value}][{pq.difficulty.value}] {pq.question_text[:80]}...\n"

        # 确定面试风格（根据历史调整）
        interview_style = self._determine_style(answer_history)

        logger.info("生成问题 #%d/%d, 难度: %s, ELO: %.0f",
                    question_index + 1, total_questions,
                    difficulty.value, elo_rating)

        response = self.llm.invoke([
            {"role": "system", "content": QUESTION_GEN_SYSTEM},
            {"role": "user", "content": QUESTION_GEN_PROMPT.format(
                job_title=job_requirements.title,
                company=job_requirements.company or "目标公司",
                tech_stack=", ".join(job_requirements.hard_skills[:10]),
                responsibilities=", ".join(job_requirements.responsibilities[:5]),
                resume_context=resume_context or "（候选人未提供简历）",
                question_index=question_index + 1,
                total_questions=total_questions,
                difficulty=difficulty.value,
                asked_types=", ".join(asked_types) if asked_types else "无",
                weak_areas=", ".join(weak_areas) if weak_areas else "全面考察",
                interview_style=interview_style,
                previous_questions=prev_q_texts or "（第一题）",
                question_id=question_id,
            )}
        ])

        try:
            data = _extract_json(response.content)
            data["question_id"] = question_id
            return InterviewQuestion(**data)
        except Exception as e:
            logger.error("问题生成 JSON 解析失败: %s", e)
            # 返回兜底问题
            return InterviewQuestion(
                question_id=question_id,
                question_text="请介绍一下你最有挑战性的项目经历",
                question_type=QuestionType.PROJECT_DEEP_DIVE,
                difficulty=difficulty,
                expected_topics=["项目经验"],
                evaluation_rubric={"overall": "评估整体作答质量"},
                follow_up_hints=["遇到了什么困难", "如何解决的"]
            )

    def _determine_style(self, answer_history: List[Dict]) -> str:
        """根据历史确定面试风格"""
        if not answer_history:
            return "友好但专业，给予候选人充分的思考时间"

        recent_scores = [
            a.get("evaluation", {}).get("overall_score", 0)
            for a in answer_history[-3:]
        ]
        if not recent_scores:
            return "标准面试节奏"

        avg = sum(recent_scores) / len(recent_scores)
        if avg >= 85:
            return "加大难度和压力，考察候选人在高压下的表现"
        elif avg >= 70:
            return "标准节奏，适时追问深挖"
        else:
            return "适当给予提示和引导，帮助候选人进入状态"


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
