"""
混合检索器 (Hybrid Search)
Dense (向量) + Sparse (BM25) + RRF 融合

技术要点：
- Dense: 使用阿里云 DashScope Embedding 做向量检索
- Sparse: 基于 jieba 分词 + TF-IDF 的关键词检索
- RRF (倒数秩融合): 将两路检索结果融合排序
"""

from typing import List, Tuple
import os
import numpy as np
from ..utils.config import (
    CHROMA_PERSIST_DIR, VECTOR_COLLECTION_NAME,
    RAG_TOP_K_RETRIEVAL, EMBEDDING_MODEL, DASHSCOPE_API_KEY,
)
from ..utils.logger import setup_logger

logger = setup_logger(__name__)


class HybridRetriever:
    """混合检索器：向量 + BM25 + RRF 融合"""

    def __init__(self):
        self._vector_store = None
        self._bm25_index = None
        self._documents = []
        self._embedder = None

    @property
    def vector_store(self):
        """懒加载向量库"""
        if self._vector_store is None:
            try:
                from langchain_chroma import Chroma
                from langchain_community.embeddings import DashScopeEmbeddings

                if os.path.exists(CHROMA_PERSIST_DIR):
                    self._vector_store = Chroma(
                        persist_directory=CHROMA_PERSIST_DIR,
                        embedding_function=DashScopeEmbeddings(
                            model=EMBEDDING_MODEL,
                            dashscope_api_key=DASHSCOPE_API_KEY,
                        ),
                        collection_name=VECTOR_COLLECTION_NAME,
                    )
                    logger.info("向量库加载成功: %s", CHROMA_PERSIST_DIR)
                else:
                    logger.warning("向量库不存在: %s", CHROMA_PERSIST_DIR)
                    self._vector_store = None
            except Exception as e:
                logger.error("向量库加载失败: %s", e)
                self._vector_store = None
        return self._vector_store

    def search(
        self,
        query: str,
        top_k: int = RAG_TOP_K_RETRIEVAL,
        alpha: float = 0.7,  # 向量权重 (0-1)，1=纯向量，0=纯关键词
    ) -> List[str]:
        """
        混合检索

        Args:
            query: 查询文本
            top_k: 返回数量
            alpha: 向量检索权重

        Returns:
            文档文本列表
        """
        dense_results = self._dense_search(query, top_k * 2)
        sparse_results = self._sparse_search(query, top_k * 2)

        # RRF 融合
        fused = self._rrf_fusion(dense_results, sparse_results, alpha=alpha, k=60)
        fused = fused[:top_k]

        if not fused and dense_results:
            fused = dense_results[:top_k]

        logger.info("混合检索: dense=%d, sparse=%d, fused=%d",
                    len(dense_results), len(sparse_results), len(fused))

        return [doc for doc, _ in fused]

    def _dense_search(self, query: str, top_k: int) -> List[Tuple[str, float]]:
        """向量检索"""
        if self.vector_store is None:
            return []

        try:
            results = self.vector_store.similarity_search_with_score(
                query, k=top_k
            )
            return [(doc.page_content, float(score)) for doc, score in results]
        except Exception as e:
            logger.error("向量检索失败: %s", e)
            return []

    def _sparse_search(self, query: str, top_k: int) -> List[Tuple[str, float]]:
        """关键词检索 — 多策略混合：jieba 分词 + 英文词匹配 + 短语匹配"""
        try:
            import jieba
            has_jieba = True
        except ImportError:
            has_jieba = False

        if not self._documents:
            return []

        # ── Step 1: 提取 query 的搜索词 (多策略) ──
        import re
        query_terms = set()

        # 策略 A: jieba 中文分词
        if has_jieba:
            query_terms.update(jieba.lcut(query))

        # 策略 B: 提取英文单词 + 数字（jieba 对中英混合分不好）
        eng_words = re.findall(r'[a-zA-Z0-9+]+', query)
        query_terms.update(w.lower() for w in eng_words)

        # 策略 C: 提取中文连续片段作为短语
        chinese_spans = re.findall(r'[一-鿿]{2,}', query)
        query_terms.update(chinese_spans)

        # 策略 D: 原始 query 中的 2-gram（捕捉短词组）
        if has_jieba:
            words = jieba.lcut(query)
            for i in range(len(words) - 1):
                query_terms.add(words[i] + words[i + 1])

        # 过滤掉纯标点/空白
        query_terms = {t.strip() for t in query_terms if t.strip() and len(t.strip()) > 1}

        # ── Step 2: 预计算 IDF ──
        n_docs = len(self._documents)
        token_idf = {}
        for t in query_terms:
            doc_count = sum(1 for d in self._documents if t.lower() in d.lower())
            token_idf[t] = 1.0 / max(1, doc_count)

        # ── Step 3: 对每个文档打分 ──
        scores = []
        for doc in self._documents:
            doc_lower = doc.lower()

            # 统计匹配的 term 及匹配次数
            matching_terms = []
            for t in query_terms:
                count = doc_lower.count(t.lower())
                if count > 0:
                    matching_terms.append((t, count))

            if not matching_terms:
                continue

            # 得分 = 每个匹配 term 的 (出现次数 * IDF) 之和
            score = sum(count * token_idf[t] for t, count in matching_terms)

            # Bonus: 精确短语匹配加分
            for span in chinese_spans:
                if span in doc:
                    score *= 1.5

            if score > 0:
                scores.append((doc, score))

        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[:top_k]

    def _char_match_search(self, query: str, top_k: int) -> List[Tuple[str, float]]:
        """字符级匹配（无 jieba 时的回退方案）"""
        if not self._documents:
            return []
        scores = []
        for doc in self._documents:
            # 简单 overlap 得分
            q_chars = set(query)
            d_chars = set(doc)
            overlap = len(q_chars & d_chars)
            score = overlap / max(1, len(q_chars))
            if score > 0:
                scores.append((doc, score))
        scores.sort(key=lambda x: x[1], reverse=True)
        return scores[:top_k]

    def _rrf_fusion(
        self,
        dense: List[Tuple[str, float]],
        sparse: List[Tuple[str, float]],
        alpha: float = 0.7,
        k: int = 60,
    ) -> List[Tuple[str, float]]:
        """
        RRF (Reciprocal Rank Fusion) 融合

        RRF_score(d) = alpha/(k + rank_dense) + (1-alpha)/(k + rank_sparse)
        """
        if not dense and not sparse:
            return []
        if not dense:
            return sparse
        if not sparse:
            return dense

        # 构建文档到排名的映射
        rank_map = {}
        for rank, (doc, _) in enumerate(dense):
            rank_map[doc] = {"dense_rank": rank + 1}
        for rank, (doc, _) in enumerate(sparse):
            if doc not in rank_map:
                rank_map[doc] = {}
            rank_map[doc]["sparse_rank"] = rank + 1

        # 计算 RRF 得分
        scores = {}
        for doc, ranks in rank_map.items():
            dr = ranks.get("dense_rank", len(dense) + 1)
            sr = ranks.get("sparse_rank", len(sparse) + 1)
            scores[doc] = alpha / (k + dr) + (1 - alpha) / (k + sr)

        # 按 RRF 得分排序
        result = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return result

    def index_documents(self, documents: List[str]):
        """索引文档列表（用于 BM25 构建）"""
        self._documents = documents
        logger.info("BM25 索引更新: %d 个文档", len(documents))
