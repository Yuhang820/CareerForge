"""
全局编排 Agent (Orchestrator)
协调简历优化和面试模拟两个子图的执行

技术要点：
- 统一入口：根据 mode 路由到对应子图
- 状态管理：管理全局状态和子图状态同步
- 异常恢复：Agent 执行失败时的降级策略
- 人机协同：管理用户反馈中断点
"""

import uuid
from typing import Dict, Any, Optional
from ..graph.resume_graph import resume_graph
from ..graph.interview_graph import interview_graph
from ..graph.state import PlatformState, create_initial_state
from ..utils.logger import setup_logger

logger = setup_logger(__name__)


class Orchestrator:
    """
    全局编排器

    对外暴露两个核心接口：
    - optimize_resume(): 简历优化全流程
    - start_interview(): 面试模拟全流程
    """

    def __init__(self):
        self.active_sessions: Dict[str, PlatformState] = {}

    # ── 简历优化 ────────────────────────────────────────

    def start_resume_optimization(
        self,
        resume_text: str,
        job_description: str,
        target_company: str = "",
        user_id: str = "anonymous",
    ) -> Dict[str, Any]:
        """
        启动简历优化流程

        Args:
            resume_text: 原始简历文本
            job_description: 职位描述
            target_company: 目标公司
            user_id: 用户标识
        """
        session_id = f"resume_{uuid.uuid4().hex[:12]}"
        logger.info("启动简历优化: session=%s", session_id)

        # 创建初始状态
        state = create_initial_state(user_id, session_id, mode="resume_optimization")
        state["resume_text"] = resume_text
        state["job_description"] = job_description
        state["target_company"] = target_company
        state["status"] = "processing"

        # 执行到中断点（human_review 之前）
        config = {"configurable": {"thread_id": session_id}}

        try:
            # 执行到 human_review 前自动暂停
            final_state = resume_graph.invoke(state, config)
            self.active_sessions[session_id] = final_state

            # 检查是否在 human_review 处暂停
            if final_state.get("status") == "waiting_user":
                return {
                    "session_id": session_id,
                    "status": "waiting_user",
                    "message": "简历已初步优化，请审核后确认",
                    "rewrites": final_state.get("rewritten_sections", []),
                    "gap_analysis": final_state.get("gap_analysis", {}),
                }
            else:
                return {
                    "session_id": session_id,
                    "status": "completed",
                    "result": final_state.get("optimization_result", {}),
                }

        except Exception as e:
            logger.error("简历优化失败: %s", e)
            return {
                "session_id": session_id,
                "status": "error",
                "error": str(e),
            }

    def resume_optimization_with_feedback(
        self,
        session_id: str,
        user_feedback: str,
    ) -> Dict[str, Any]:
        """
        用户反馈后恢复简历优化流程

        Args:
            session_id: 会话 ID
            user_feedback: 用户反馈 ("approve" / "revise")
        """
        logger.info("恢复简历优化: session=%s, feedback=%s", session_id, user_feedback)

        state = self.active_sessions.get(session_id)
        if not state:
            return {"error": "会话不存在或已过期"}

        config = {"configurable": {"thread_id": session_id}}

        try:
            # 注入用户反馈到 checkpoint，然后从断点恢复
            resume_graph.update_state(config, {"user_feedback": user_feedback})
            final_state = resume_graph.invoke(None, config)
            self.active_sessions[session_id] = final_state

            if final_state.get("status") == "completed":
                return {
                    "session_id": session_id,
                    "status": "completed",
                    "result": final_state.get("optimization_result", {}),
                }
            elif final_state.get("status") == "waiting_user":
                return {
                    "session_id": session_id,
                    "status": "waiting_user",
                    "rewrites": final_state.get("rewritten_sections", []),
                }

        except Exception as e:
            logger.error("恢复简历优化失败: %s", e)
            return {"session_id": session_id, "status": "error", "error": str(e)}

    # ── 面试模拟 ────────────────────────────────────────

    def start_interview(
        self,
        job_title: str,
        company: str = "",
        resume_text: str = "",
        total_questions: int = 10,
        interview_mode: str = "practice",
        user_id: str = "anonymous",
    ) -> Dict[str, Any]:
        """
        启动面试模拟

        Args:
            job_title: 岗位名称
            company: 公司名称
            resume_text: 候选人简历（可选）
            total_questions: 面试题数
            interview_mode: "practice" / "simulation"
            user_id: 用户标识
        """
        session_id = f"interview_{uuid.uuid4().hex[:12]}"
        logger.info("启动面试模拟: session=%s, 岗位=%s", session_id, job_title)

        state = create_initial_state(user_id, session_id, mode="interview_simulation")
        state["interview_job_title"] = job_title
        state["interview_company"] = company
        state["interview_resume_context"] = resume_text
        state["total_questions"] = total_questions
        state["interview_mode"] = interview_mode
        state["status"] = "processing"

        config = {"configurable": {"thread_id": session_id}}

        try:
            # 执行到第一个问题生成
            final_state = interview_graph.invoke(state, config)
            self.active_sessions[session_id] = final_state

            current_q = final_state.get("current_question", {})
            return {
                "task_id": session_id,
                "session_id": session_id,
                "status": "waiting_user",
                "session_complete": False,
                "current_question": current_q,
                "question_index": final_state.get("question_index", 0),
                "total_questions": total_questions,
                "difficulty": final_state.get("current_difficulty", "L2"),
            }

        except Exception as e:
            logger.error("启动面试失败: %s", e)
            return {"session_id": session_id, "status": "error", "error": str(e)}

    def submit_answer(
        self,
        session_id: str,
        answer_text: str,
    ) -> Dict[str, Any]:
        """
        提交面试作答并恢复图执行
        """
        logger.info("提交作答: session=%s", session_id)

        state = self.active_sessions.get(session_id)
        if not state:
            return {"error": "会话不存在或已过期"}

        config = {"configurable": {"thread_id": session_id}}

        try:
            # 注入用户答案到图中，然后从 evaluate 节点恢复执行
            interview_graph.update_state(config, {"current_answer": answer_text})
            final_state = interview_graph.invoke(None, config)
            self.active_sessions[session_id] = final_state

            if final_state.get("status") == "completed":
                return {
                    "task_id": session_id,
                    "session_id": session_id,
                    "status": "completed",
                    "session_complete": True,
                    "diagnostic_report": final_state.get("diagnostic_report", {}),
                    "elo_rating": final_state.get("elo_rating", 1500),
                }

            evaluation = final_state.get("evaluation_result", {})
            current_q = final_state.get("current_question", {})

            return {
                "task_id": session_id,
                "session_id": session_id,
                "status": "waiting_user",
                "session_complete": False,
                "evaluation": evaluation,
                "next_question": current_q,
                "question_index": final_state.get("question_index", 0),
                "total_questions": final_state.get("total_questions", 10),
                "difficulty": final_state.get("current_difficulty", "L2"),
                "elo_rating": final_state.get("elo_rating", 1500),
            }

        except Exception as e:
            logger.error("提交作答失败: %s", e)
            return {"session_id": session_id, "status": "error", "error": str(e)}

    def get_session_state(self, session_id: str) -> Optional[Dict]:
        """获取会话状态"""
        state = self.active_sessions.get(session_id)
        if state:
            # 返回可序列化的子集
            return {
                "session_id": state.get("session_id"),
                "status": state.get("status"),
                "mode": state.get("mode"),
                "messages": state.get("messages", [])[-10:],  # 最近10条
            }
        return None


# 全局单例
orchestrator = Orchestrator()
