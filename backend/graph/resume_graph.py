"""
简历优化子图 (LangGraph StateGraph)

工作流:
  parse_resume → analyze_jd → retrieve_knowledge
  → critique → [route] → rewrite → fact_check → human_review
  → (revise loop) → finalize

技术要点：
- 条件路由：根据差距分析严重程度决定是否跳过重写
- 人机协同环：重写后暂停等待用户确认，不满意则重新修改
- 事实校验门禁: fact_check 不通过则自动触发重新改写
"""

import uuid
from typing import Literal
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from .state import PlatformState
from ..agents.resume_parser import parse_resume
from ..agents.jd_analyzer import analyze_job_description
from ..agents.rag_retriever import RAGRetrieverAgent
from ..agents.resume_critic import critique_resume
from ..agents.resume_rewriter import rewrite_sections
from ..agents.fact_checker import FactChecker
from ..models.schemas import StructuredResume, JobRequirements
from ..utils.logger import setup_logger

logger = setup_logger(__name__)

# 全局实例（单例）
rag_agent = RAGRetrieverAgent()
fact_checker = FactChecker()


# ── 节点函数 ───────────────────────────────────────────

def node_parse_resume(state: PlatformState) -> PlatformState:
    """节点1: 解析简历"""
    logger.info("[ResumeGraph] 解析简历")
    resume = parse_resume(state["resume_text"])
    state["resume_structured"] = resume.model_dump()
    state["messages"].append({
        "role": "system",
        "content": f"简历解析完成，识别到 {len(resume.sections)} 个段落"
    })
    return state


def node_analyze_jd(state: PlatformState) -> PlatformState:
    """节点2: 分析职位描述"""
    logger.info("[ResumeGraph] 分析 JD")
    jd = analyze_job_description(
        state["job_description"],
        state.get("target_company", "")
    )
    state["job_requirements"] = jd.model_dump()
    state["messages"].append({
        "role": "system",
        "content": f"JD分析完成，识别到 {len(jd.hard_skills)} 项硬技能要求"
    })
    return state


def node_retrieve_knowledge(state: PlatformState) -> PlatformState:
    """节点3: RAG 知识检索"""
    logger.info("[ResumeGraph] RAG 检索")
    jd = state.get("job_requirements", {})
    resume = state.get("resume_structured", {})

    query = (
        f"如何优化简历以匹配{jd.get('title', '目标岗位')}岗位？"
        f"需要突出{', '.join(jd.get('hard_skills', [])[:5])}等技能。"
    )
    context = str(resume.get("entities", {})) if resume else None
    docs = rag_agent.retrieve(query, context=context, top_k=10, top_k_rerank=5)
    state["rag_context"] = docs
    state["messages"].append({
        "role": "system",
        "content": f"知识检索完成，获取 {len(docs)} 个相关参考片段"
    })
    return state


def node_critique(state: PlatformState) -> PlatformState:
    """节点4: 差距分析"""
    logger.info("[ResumeGraph] 差距分析")
    resume = StructuredResume(**state["resume_structured"])
    jd = JobRequirements(**state["job_requirements"])
    gap = critique_resume(resume, jd, state.get("rag_context", []))
    state["gap_analysis"] = gap.model_dump()
    state["messages"].append({
        "role": "system",
        "content": f"差距分析完成，匹配度: {gap.overall_score:.0f}/100"
    })
    return state


def node_rewrite(state: PlatformState) -> PlatformState:
    """节点5: 重写简历段落（批量）"""
    logger.info("[ResumeGraph] 批量重写 (第 %d 轮)", state.get("revision_round", 0) + 1)

    gap = state.get("gap_analysis", {})
    gaps = gap.get("gaps", [])
    resume = state.get("resume_structured", {})
    jd = state.get("job_requirements", {})
    keywords = jd.get("keywords", []) + jd.get("hard_skills", [])

    # 收集所有待重写的段落
    sections_to_rewrite = []
    for section in resume.get("sections", []):
        section_gaps = [
            g for g in gaps
            if g.get("dimension", "").lower() in
               [section.get("section_type", "").lower(), "overall", "structure_quality",
                "keyword_coverage", "project_highlight"]
        ]
        if section_gaps:
            sections_to_rewrite.append({
                "section_type": section.get("section_type", "experience"),
                "content": section.get("content", ""),
                "gaps": section_gaps,
            })

    rewrites = []
    if sections_to_rewrite:
        from ..agents.resume_rewriter import rewrite_all_sections
        batch_results = rewrite_all_sections(
            sections=sections_to_rewrite,
            keywords=keywords,
            rag_context=state.get("rag_context", []),
        )
        rewrites.extend(batch_results)

    state["rewritten_sections"] = rewrites
    state["revision_round"] = state.get("revision_round", 0) + 1
    state["messages"].append({
        "role": "system",
        "content": f"重写完成，优化了 {len(rewrites)} 个段落"
    })
    return state


def node_fact_check(state: PlatformState) -> PlatformState:
    """节点6: 事实校验（批量）"""
    logger.info("[ResumeGraph] 批量事实校验")
    rewrites = state.get("rewritten_sections", [])
    if rewrites:
        pairs = [{"original_text": rw.get("original_text", ""),
                  "rewritten_text": rw.get("rewritten_text", ""),
                  "section_type": rw.get("section_type", "?")}
                 for rw in rewrites]
        results = fact_checker.validate_all(pairs)
        for rw, result in zip(rewrites, results):
            rw["facts_preserved"] = result["is_valid"]
            rw["violations"] = result.get("violations", [])
    else:
        results = []

    state["fact_check_results"] = results
    all_valid = all(r.get("is_valid", False) for r in results)
    state["messages"].append({
        "role": "system",
        "content": f"事实校验: {'通过' if all_valid else '发现不一致'}"
    })
    # 标记进入人工审核（interrupt_before 将在此后暂停）
    state["status"] = "waiting_user"
    return state


def node_human_review(state: PlatformState) -> PlatformState:
    """节点7: 人机协同——等待用户反馈"""
    logger.info("[ResumeGraph] 等待用户反馈")
    state["status"] = "waiting_user"
    # 在实际部署中，这里会暂停执行并通过 WebSocket/API 通知前端
    return state


def node_finalize(state: PlatformState) -> PlatformState:
    """节点8: 生成最终结果 + 拼接完整简历"""
    logger.info("[ResumeGraph] 生成最终优化报告")

    # 拼接完整简历：原文 + 改写后的段落
    original = state.get("resume_text", "")
    rewritten = state.get("rewritten_sections", [])

    # 构建改写映射 {original_text: rewritten_text}
    rewrite_map = {}
    for rw in rewritten:
        if rw.get("original_text") and rw.get("rewritten_text"):
            rewrite_map[rw["original_text"]] = rw["rewritten_text"]

    # 在原文中逐个替换
    assembled = original
    for orig, new in rewrite_map.items():
        if orig.strip() in assembled:
            assembled = assembled.replace(orig.strip(), new.strip())

    state["optimization_result"] = {
        "structured_resume": state.get("resume_structured"),
        "job_requirements": state.get("job_requirements"),
        "gap_analysis": state.get("gap_analysis"),
        "rewrites": rewritten,
        "assembled_resume": assembled,  # 完整优化后的简历
        "rag_context_used": state.get("rag_context", []),
        "revision_rounds": state.get("revision_round", 0),
    }
    state["status"] = "completed"
    state["messages"].append({
        "role": "system",
        "content": "简历优化完成！"
    })
    return state


# ── 路由函数 ───────────────────────────────────────────

def route_after_critique(state: PlatformState) -> Literal["rewrite", "finalize"]:
    """差距分析后的路由：评分 < 70 或有 critical 差距则触发重写"""
    gap = state.get("gap_analysis", {})
    overall = gap.get("overall_score", 0)
    critical_gaps = [g for g in gap.get("gaps", []) if g.get("severity") == "critical"]

    if critical_gaps or overall < 85:
        logger.info("匹配度 %.1f，%d 个严重差距 → 触发重写", overall, len(critical_gaps))
        return "rewrite"
    logger.info("匹配度 %.1f ≥ 85，跳过重写", overall)
    return "finalize"


def route_after_fact_check(state: PlatformState) -> Literal["rewrite", "human_review"]:
    """事实校验后的路由：不一致则回退重写"""
    results = state.get("fact_check_results", [])
    all_valid = all(r.get("is_valid", False) for r in results)

    round_num = state.get("revision_round", 0)
    if not all_valid and round_num < 2:
        logger.warning(f"事实不一致 (round {round_num}/2)，触发重新改写")
        return "rewrite"

    if round_num >= 2:
        logger.info(f"已达最大重写轮数 ({round_num}/2)，进入人工审核")
    return "human_review"


def route_after_human_review(state: PlatformState) -> Literal["rewrite", "finalize"]:
    """用户反馈后的路由"""
    feedback = state.get("user_feedback", "")
    if feedback.lower() in ("revise", "修改", "不满意", "重写", "再改改"):
        return "rewrite"
    return "finalize"


# ── 构建子图 ───────────────────────────────────────────

def build_resume_graph() -> StateGraph:
    """构建简历优化子图"""
    workflow = StateGraph(PlatformState)

    # 添加节点
    workflow.add_node("parse_resume", node_parse_resume)
    workflow.add_node("analyze_jd", node_analyze_jd)
    workflow.add_node("retrieve_knowledge", node_retrieve_knowledge)
    workflow.add_node("critique", node_critique)
    workflow.add_node("rewrite", node_rewrite)
    workflow.add_node("fact_check", node_fact_check)
    workflow.add_node("human_review", node_human_review)
    workflow.add_node("finalize", node_finalize)

    # 设置入口
    workflow.set_entry_point("parse_resume")

    # 线性流程
    workflow.add_edge("parse_resume", "analyze_jd")
    workflow.add_edge("analyze_jd", "retrieve_knowledge")
    workflow.add_edge("retrieve_knowledge", "critique")

    # 条件路由：需要重写吗？
    workflow.add_conditional_edges(
        "critique",
        route_after_critique,
        {"rewrite": "rewrite", "finalize": "finalize"}
    )

    # 重写 → 事实校验
    workflow.add_edge("rewrite", "fact_check")

    # 事实校验后的路由
    workflow.add_conditional_edges(
        "fact_check",
        route_after_fact_check,
        {"rewrite": "rewrite", "human_review": "human_review"}
    )

    # 用户反馈后的路由
    workflow.add_conditional_edges(
        "human_review",
        route_after_human_review,
        {"rewrite": "rewrite", "finalize": "finalize"}
    )

    # 终点
    workflow.add_edge("finalize", END)

    return workflow


# 编译图（带内存检查点，支持人机协同暂停/恢复）
resume_graph = build_resume_graph().compile(
    checkpointer=MemorySaver(),
    interrupt_before=["human_review"],  # 生产模式：重写后暂停，等用户审核
)
