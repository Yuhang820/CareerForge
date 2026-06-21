"""
面试模拟子图 (LangGraph StateGraph)

工作流:
  init_session → generate_question → [tts_deliver] → wait_answer
  → evaluate → [adapt_difficulty] → [loop] → generate_report

技术要点：
- 自适应难度循环：根据 ELO 评分动态调整题目难度
- 面试循环：generate → answer → evaluate → adapt → loop
- 完整的面试状态追踪
"""

from typing import Literal
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from .state import PlatformState
from ..agents.question_generator import QuestionGenerator
from ..agents.interview_evaluator import InterviewEvaluator
from ..agents.diagnostic_agent import DiagnosticAgent
from ..models.schemas import InterviewQuestion, JobRequirements
from ..utils.config import ELO_INITIAL_RATING, ELO_K_FACTOR
from ..utils.logger import setup_logger

logger = setup_logger(__name__)

# 全局实例
question_gen = QuestionGenerator()
evaluator = InterviewEvaluator()
diagnostic_agent = DiagnosticAgent()


# ── ELO 更新函数 ───────────────────────────────────────

def update_elo(
    current_elo: float,
    question_score: float,
    question_difficulty: str,
) -> float:
    """
    基于作答表现更新 ELO 评分

    Args:
        current_elo: 当前 ELO 分数
        question_score: 作答得分 (0-100)
        question_difficulty: 题目难度等级
    """
    # 难度对应的期望分
    difficulty_expected = {
        "L1": 0.85,   # 基础知识应该得高分
        "L2": 0.75,
        "L3": 0.65,
        "L4": 0.55,
        "L5": 0.45,   # 高难度题不期望得高分
    }

    expected_score = difficulty_expected.get(question_difficulty, 0.7) * 100
    actual_score = question_score

    # ELO 更新公式
    S = 1.0 if actual_score >= expected_score else 0.0
    E = 1.0 / (1 + 10 ** ((expected_score - actual_score) / 400))
    new_elo = current_elo + ELO_K_FACTOR * (S - E)

    logger.info("ELO: %.0f → %.0f (score: %.0f, expected: %.0f)",
                current_elo, new_elo, actual_score, expected_score)
    return round(new_elo, 1)


# ── 节点函数 ───────────────────────────────────────────

def node_init_session(state: PlatformState) -> PlatformState:
    """初始化面试会话"""
    logger.info("[InterviewGraph] 初始化面试: %s", state.get("interview_job_title"))
    state["elo_rating"] = ELO_INITIAL_RATING
    state["question_index"] = 0
    state["current_difficulty"] = "L2"
    state["status"] = "in_progress"
    state["answer_history"] = []

    state["messages"].append({
        "role": "system",
        "content": (
            f"面试开始！岗位: {state.get('interview_job_title', '未指定')}，"
            f"共 {state.get('total_questions', 10)} 题"
        )
    })
    return state


def node_generate_question(state: PlatformState) -> PlatformState:
    """生成下一个面试问题"""
    idx = state.get("question_index", 0)
    total = state.get("total_questions", 10)
    logger.info("[InterviewGraph] 生成问题 #%d/%d", idx + 1, total)

    # 构建简化版岗位需求
    job_req = JobRequirements(
        title=state.get("interview_job_title", "软件工程师"),
        company=state.get("interview_company", ""),
        hard_skills=[],
        soft_skills=[],
        responsibilities=[],
        implicit_requirements=[],
        keywords=[],
    )

    # 从历史中提取薄弱领域
    weak_areas = _extract_weak_areas(state.get("answer_history", []))

    # 历史问题
    prev_questions = [
        InterviewQuestion(**h["question"])
        for h in state.get("answer_history", [])
        if "question" in h
    ]

    question = question_gen.generate(
        job_requirements=job_req,
        question_index=idx,
        total_questions=total,
        elo_rating=state.get("elo_rating", ELO_INITIAL_RATING),
        answer_history=state.get("answer_history", []),
        resume_context=state.get("interview_resume_context", ""),
        weak_areas=weak_areas,
        previous_questions=prev_questions,
    )

    state["current_question"] = question.model_dump()
    state["messages"].append({
        "role": "assistant",
        "content": f"📝 第{idx+1}题 [{question.difficulty.value}]: {question.question_text}"
    })
    return state


def node_tts_deliver(state: PlatformState) -> PlatformState:
    """TTS 语音输出（占位节点）"""
    # 实际部署时，这里会调用 TTS 引擎
    state["messages"].append({
        "role": "system",
        "content": "🎤 (语音播报已就绪)"
    })
    return state


def node_wait_answer(state: PlatformState) -> PlatformState:
    """等待用户作答"""
    logger.info("[InterviewGraph] 等待用户作答")
    state["status"] = "waiting_user"
    return state


def node_evaluate(state: PlatformState) -> PlatformState:
    """评估作答"""
    current_q = state.get("current_question", {})
    answer = state.get("current_answer", "")

    if not current_q or not answer:
        state["evaluation_result"] = {
            "overall_score": 0,
            "feedback": "未收到有效作答"
        }
        return state

    logger.info("[InterviewGraph] 评估作答: %s", current_q.get("question_id"))
    question = InterviewQuestion(**current_q)

    evaluation = evaluator.evaluate(
        question=question,
        answer_text=answer,
        answer_history=state.get("answer_history", []),
    )

    state["evaluation_result"] = evaluation.model_dump()

    # 记录到历史
    state["answer_history"].append({
        "question": current_q,
        "answer": answer,
        "evaluation": evaluation.model_dump(),
    })

    state["messages"].append({
        "role": "system",
        "content": f"📊 得分: {evaluation.overall_score}/100 — {evaluation.feedback}"
    })
    return state


def node_adapt_difficulty(state: PlatformState) -> PlatformState:
    """自适应难度调整"""
    logger.info("[InterviewGraph] 调整难度")

    evaluation = state.get("evaluation_result", {})
    score = evaluation.get("overall_score", 50)
    current_diff = state.get("current_difficulty", "L2")

    # 更新 ELO
    new_elo = update_elo(
        state.get("elo_rating", ELO_INITIAL_RATING),
        score,
        current_diff,
    )
    state["elo_rating"] = new_elo

    # 根据新 ELO 调整难度
    from ..agents.question_generator import elo_to_difficulty
    from ..models.schemas import DifficultyLevel
    new_diff = elo_to_difficulty(new_elo)
    state["current_difficulty"] = new_diff.value

    # 题号递增
    state["question_index"] = state.get("question_index", 0) + 1

    logger.info("难度调整: %s → %s, ELO: %.0f", current_diff, new_diff.value, new_elo)
    return state


def node_generate_report(state: PlatformState) -> PlatformState:
    """生成诊断报告"""
    logger.info("[InterviewGraph] 生成诊断报告")

    report = diagnostic_agent.generate_report(
        session_id=state.get("session_id", ""),
        job_title=state.get("interview_job_title", ""),
        company=state.get("interview_company", ""),
        answer_history=state.get("answer_history", []),
        final_elo=state.get("elo_rating", ELO_INITIAL_RATING),
    )

    state["diagnostic_report"] = report.model_dump()
    state["status"] = "completed"
    state["messages"].append({
        "role": "system",
        "content": "✅ 面试完成！诊断报告已生成。"
    })
    return state


# ── 路由函数 ───────────────────────────────────────────

def route_after_evaluate(state: PlatformState) -> Literal["continue", "report"]:
    """评估后的路由：继续下一题还是生成报告"""
    idx = state.get("question_index", 0)
    total = state.get("total_questions", 10)
    if idx < total:
        return "continue"
    return "report"


# ── 辅助函数 ───────────────────────────────────────────

def _extract_weak_areas(history: list) -> list:
    """从作答历史中提取薄弱领域"""
    weak = []
    for h in history:
        eval_data = h.get("evaluation", {})
        scores = eval_data.get("scores", {})
        for dim, score in scores.items():
            if score < 60:
                weak.append(dim)
    return list(set(weak)) if weak else []


# ── 构建子图 ───────────────────────────────────────────

def build_interview_graph() -> StateGraph:
    """构建面试模拟子图"""
    workflow = StateGraph(PlatformState)

    workflow.add_node("init_session", node_init_session)
    workflow.add_node("generate_question", node_generate_question)
    workflow.add_node("tts_deliver", node_tts_deliver)
    workflow.add_node("evaluate", node_evaluate)
    workflow.add_node("adapt_difficulty", node_adapt_difficulty)
    workflow.add_node("generate_report", node_generate_report)

    workflow.set_entry_point("init_session")

    # 主流程（路由在 adapt_difficulty 之后，确保 question_index 已递增）
    workflow.add_edge("init_session", "generate_question")
    workflow.add_edge("generate_question", "tts_deliver")
    workflow.add_edge("tts_deliver", "evaluate")
    workflow.add_edge("evaluate", "adapt_difficulty")

    workflow.add_conditional_edges(
        "adapt_difficulty",
        route_after_evaluate,
        {"continue": "generate_question", "report": "generate_report"}
    )

    # 终点
    workflow.add_edge("generate_report", END)

    return workflow


interview_graph = build_interview_graph().compile(
    checkpointer=MemorySaver(),    #状态持久化 记住每道题的进度
    interrupt_before=["evaluate"],  # 出题后暂停，等待用户输入答案
)
