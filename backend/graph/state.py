"""
LangGraph 全局状态定义
定义了在整个多Agent流程中共享和传递的状态
"""

from typing import TypedDict, List, Dict, Any, Optional, Annotated
import operator


class PlatformState(TypedDict):
    """
    CareerForge 平台全局状态

    这个状态对象在整个 LangGraph 工作流中流转，
    各 Agent 节点读取需要的字段，更新产出的字段。
    """
    # ── 用户标识 ──────────────────────────────────────
    user_id: str
    session_id: str

    # ── 简历优化模块状态 ──────────────────────────────
    # 输入
    resume_text: str                          # 原始简历文本
    job_description: str                      # 职位描述文本
    target_company: str                       # 目标公司

    # 中间结果
    resume_structured: Optional[Dict]         # 结构化简历 (ResumeParser 产出)
    job_requirements: Optional[Dict]          # 岗位需求模型 (JDAnalyzer 产出)
    rag_context: List[str]                    # RAG 检索到的知识上下文
    gap_analysis: Optional[Dict]              # 差距分析结果 (ResumeCritic 产出)
    rewritten_sections: List[Dict]            # 重写后的简历段落
    fact_check_results: List[Dict]            # 事实校验结果

    # 人机协同
    user_feedback: str                        # 用户对重写结果的反馈
    revision_round: int                       # 当前修改轮次

    # 最终输出
    optimization_result: Optional[Dict]       # 完整优化结果

    # ── 面试模拟模块状态 ──────────────────────────────
    interview_mode: str                       # "practice" / "simulation"
    interview_job_title: str
    interview_company: str
    interview_resume_context: str

    question_queue: List[Dict]                # 已生成的待回答问题
    current_question: Optional[Dict]          # 当前问题
    question_index: int                       # 当前题号 (从0开始)
    total_questions: int                      # 总题数

    current_difficulty: str                   # 当前难度等级
    elo_rating: float                         # ELO 实时评分

    answer_history: List[Dict]                # 完整作答历史
    current_answer: str                       # 当前作答文本

    evaluation_result: Optional[Dict]         # 当前作答评估
    diagnostic_report: Optional[Dict]         # 最终诊断报告

    # ── 控制流 ────────────────────────────────────────
    mode: str                                 # "resume_optimization" / "interview_simulation"
    next_action: str                          # 动态路由决策
    error: Optional[str]                      # 错误信息
    status: str                               # "idle" / "processing" / "waiting_user" / "completed" / "error"

    # ── 消息日志 ──────────────────────────────────────
    messages: Annotated[List[Dict], operator.add]  # 对话消息（用于聊天界面）


def create_initial_state(
    user_id: str,
    session_id: str,
    mode: str = "resume_optimization",
) -> PlatformState:
    """创建初始状态"""
    return PlatformState(
        user_id=user_id,
        session_id=session_id,
        mode=mode,
        status="idle",
        next_action="start",
        error=None,
        resume_text="",
        job_description="",
        target_company="",
        rag_context=[],
        rewritten_sections=[],
        fact_check_results=[],
        user_feedback="",
        revision_round=0,
        question_queue=[],
        question_index=0,
        total_questions=10,
        current_difficulty="L2",
        elo_rating=1500.0,
        answer_history=[],
        current_answer="",
        messages=[],
    )
