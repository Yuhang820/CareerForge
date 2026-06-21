"""
RAG 检索 Agent
执行混合检索 + 自评估，确保检索到的知识上下文高质量

技术要点：
- 查询重写：将用户查询拆解为多个子查询，提高召回率
- 混合检索：向量检索 + BM25 关键词检索 + RRF 融合
- 自评估 (Self-RAG): LLM 评估检索结果相关性，不足则重试
"""

from typing import List, Optional
from ..utils.llm_factory import get_fast_llm
from ..utils.logger import setup_logger
from ..rag.retriever import HybridRetriever
from ..rag.reranker import Reranker
from ..utils.config import RAG_TOP_K_RETRIEVAL, RAG_TOP_K_RERANK, RAG_SIMILARITY_THRESHOLD

logger = setup_logger(__name__)

# ── 查询重写 Prompt ────────────────────────────────────
QUERY_REWRITE_SYSTEM = """你是一个查询优化专家。将用户的复杂查询拆解为2-4个更聚焦的子查询，
每个子查询从不同角度检索相关信息。子查询之间用换行分隔。只输出子查询，不要输出任何解释。"""

# ── Self-RAG 评估 Prompt ────────────────────────────────
SELF_RAG_SYSTEM = """你是一个检索质量评估专家。评估检索到的文档片段是否对回答用户问题有帮助。

评估标准：
- score >= 0.8: 文档高度相关，直接有用
- score 0.5-0.8: 文档部分相关
- score < 0.5: 文档基本无关

输出JSON: {"scores": [0.8, 0.6, ...], "overall_relevance": 0.7, "need_retry": false}
如果 overall_relevance < 0.5，设置 need_retry = true"""


class RAGRetrieverAgent:
    """知识检索增强 Agent"""

    def __init__(self):
        self.retriever = HybridRetriever()
        self.reranker = Reranker()
        self._llm = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_fast_llm()
        return self._llm

    def retrieve(
        self,
        query: str,
        context: Optional[str] = None,
        top_k: int = RAG_TOP_K_RETRIEVAL,
        top_k_rerank: int = RAG_TOP_K_RERANK,
        max_retry: int = 2,
    ) -> List[str]:
        """
        执行完整的检索管道：查询重写 → 混合检索 → 重排序 → Self-RAG 评估

        Args:
            query: 用户查询
            context: 额外的上下文（如简历/JD信息）
            top_k: 初始检索数量
            top_k_rerank: 重排序后保留数量
            max_retry: 最大重试次数
        """
        logger.info("RAG 检索开始: %s", query[:80])

        # Step 1: 查询重写（如果查询足够复杂）
        sub_queries = self._rewrite_query(query, context)

        # Step 2: 对每个子查询执行混合检索
        all_docs = []
        for sq in sub_queries:
            docs = self.retriever.search(sq, top_k=top_k)
            all_docs.extend(docs)

        # 去重
        all_docs = self._deduplicate(all_docs)
        logger.info("混合检索召回 %d 个文档片段", len(all_docs))

        # Step 3: Cross-Encoder 重排序
        reranked = self.reranker.rerank(query, all_docs, top_k=top_k_rerank)

        # Step 4: Self-RAG 质量评估
        for attempt in range(max_retry):
            assessment = self._self_rag_assess(query, reranked)
            if not assessment.get("need_retry", False):
                break
            logger.warning("检索质量不足 (attempt %d/%d)，触发重试",
                          attempt + 1, max_retry)
            # 用重写后的查询重新检索
            new_docs = self.retriever.search(
                self._reformulate_query(query, assessment),
                top_k=top_k
            )
            reranked = self.reranker.rerank(query, new_docs, top_k=top_k_rerank)

        logger.info("RAG 检索完成，最终返回 %d 个片段", len(reranked))
        return reranked

    def _rewrite_query(self, query: str, context: Optional[str] = None) -> List[str]:
        """查询重写/分解"""
        # 简单查询不需要重写
        if len(query) < 30:
            return [query]

        prompt = f"原始查询: {query}"
        if context:
            prompt += f"\n\n上下文信息: {context[:500]}"

        response = self.llm.invoke([
            {"role": "system", "content": QUERY_REWRITE_SYSTEM},
            {"role": "user", "content": prompt}
        ])

        sub_queries = [q.strip() for q in response.content.strip().split("\n")
                      if q.strip() and len(q.strip()) > 5]
        # 始终保留原始查询
        if query not in sub_queries:
            sub_queries.insert(0, query)
        logger.info("查询重写: %d 个子查询", len(sub_queries))
        return sub_queries if sub_queries else [query]

    def _self_rag_assess(self, query: str, docs: List[str]) -> dict:
        """Self-RAG: 评估检索质量"""
        if not docs:
            return {"need_retry": True}

        doc_text = "\n\n---\n\n".join(
            f"[{i+1}] {d[:300]}" for i, d in enumerate(docs)
        )

        response = self.llm.invoke([
            {"role": "system", "content": SELF_RAG_SYSTEM},
            {"role": "user", "content": f"查询: {query}\n\n检索文档:\n{doc_text}"}
        ])

        try:
            return _extract_json(response.content)
        except Exception:
            return {"need_retry": False}

    def _reformulate_query(self, original_query: str, assessment: dict) -> str:
        """根据 Self-RAG 反馈重新构造查询"""
        return (
            f"{original_query} "
            f"(需要更多关于技能匹配和项目经验的深度信息)"
        )

    def _deduplicate(self, docs: List[str]) -> List[str]:
        """文本去重"""
        seen = set()
        unique = []
        for doc in docs:
            key = doc[:100]  # 以前100字符作为去重键
            if key not in seen:
                seen.add(key)
                unique.append(doc)
        return unique


def _extract_json(text: str) -> dict:
    import json
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])
    return {}
