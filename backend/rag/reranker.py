"""
重排序器 (Re-Ranker)
支持三种方法: Cross-Encoder 模型 / LLM API / 关键词重叠

技术要点：
- Cross-Encoder: BGE-Reranker-v2-m3 (多语言, 4060 8G 可跑)
- LLM: 通义千问 zero-shot 评分
- 本地推理优先, API 作为 fallback
"""

from typing import List, Tuple
from ..utils.llm_factory import get_fast_llm
from ..utils.logger import setup_logger

logger = setup_logger(__name__)


class Reranker:
    """检索结果重排序器"""

    def __init__(self, method: str = "cross_encoder"):
        """
        Args:
            method: 重排序方法
                - "cross_encoder": 本地 Cross-Encoder 模型 (BGE-Reranker)
                - "llm": LLM API 评分
                - "simple": 关键词 Jaccard 得分
        """
        self.method = method
        self._llm = None
        self._ce_model = None
        self._ce_tokenizer = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_fast_llm()
        return self._llm

    def _load_cross_encoder(self):
        """懒加载 Cross-Encoder 模型 (首次调用时下载, ~2.2GB)"""
        if self._ce_model is not None:
            return

        model_name = "BAAI/bge-reranker-v2-m3"

        # 方式 A: 用 sentence-transformers (更简洁)
        try:
            from sentence_transformers import CrossEncoder
            logger.info("加载 Cross-Encoder: %s (sentence-transformers)", model_name)
            self._ce_model = CrossEncoder(
                model_name,
                device="cuda",          # GPU 推理
                max_length=512,          # 截断到 512 tokens
            )
            logger.info("Cross-Encoder 加载成功")
            return
        except ImportError:
            logger.debug("sentence-transformers 未安装, 尝试 transformers")

        # 方式 B: 直接用 transformers (更轻量)
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            logger.info("加载 Cross-Encoder: %s (transformers)", model_name)
            self._ce_tokenizer = AutoTokenizer.from_pretrained(model_name)
            self._ce_model = AutoModelForSequenceClassification.from_pretrained(model_name)
            self._ce_model.eval()

            if torch.cuda.is_available():
                self._ce_model = self._ce_model.cuda()
                logger.info("Cross-Encoder 加载成功 (GPU)")
            else:
                logger.info("Cross-Encoder 加载成功 (CPU, 较慢)")
        except ImportError:
            logger.warning("transformers 也未安装, 无法使用 Cross-Encoder")
            self.method = "simple"

    def _cross_encoder_rerank(self, query: str, documents: List[str]) -> List[float]:
        """
        Cross-Encoder 重排序
        对每个 (query, doc) pair 独立打分，比 bi-encoder 更精确

        原理: Cross-Encoder 把 query 和 doc 拼在一起送入 Transformer,
              做一次完整的 self-attention, 输出一个相关性分数。
              Bi-encoder (向量检索) 是分别编码再算余弦,
              信息交互少 → 精度不如 Cross-Encoder。
        """
        self._load_cross_encoder()
        if self._ce_model is None:
            logger.warning("Cross-Encoder 不可用, 回退到 simple 重排")
            return self._simple_rerank(query, documents)

        if hasattr(self._ce_model, 'predict'):
            # sentence-transformers CrossEncoder 接口
            pairs = [[query, doc] for doc in documents]
            scores = self._ce_model.predict(
                pairs,
                batch_size=16,
                show_progress_bar=False,
                convert_to_tensor=True,
            )
            return scores.cpu().tolist()
        else:
            # transformers 原生接口
            import torch
            pairs = [[query, doc] for doc in documents]
            inputs = self._ce_tokenizer(
                pairs,
                padding=True,
                truncation=True,
                max_length=512,
                return_tensors="pt",
            )
            if torch.cuda.is_available():
                inputs = {k: v.cuda() for k, v in inputs.items()}

            with torch.no_grad():
                logits = self._ce_model(**inputs, return_dict=True).logits
                scores = logits.view(-1).cpu().tolist()

            return scores

    def rerank(
        self,
        query: str,
        documents: List[str],
        top_k: int = 5,
    ) -> List[str]:
        """
        对检索结果重排序

        Args:
            query: 查询文本
            documents: 候选文档列表
            top_k: 返回数量

        Returns:
            重排序后的文档文本列表
        """
        if not documents:
            return []

        if len(documents) <= top_k:
            return documents

        # 根据 method 选择打分函数
        if self.method == "cross_encoder":
            scores = self._cross_encoder_rerank(query, documents)
        elif self.method == "llm":
            scores = self._llm_rerank(query, documents)
        else:  # "simple"
            scores = self._simple_rerank(query, documents)

        # 排序 + 截取 top_k
        ranked = sorted(zip(documents, scores), key=lambda x: x[1], reverse=True)
        result = [doc for doc, _ in ranked[:top_k]]

        logger.info("重排序 (%s): %d → %d 个文档, top1_score=%.3f",
                    self.method, len(documents), len(result),
                    ranked[0][1] if ranked else 0)
        return result

    def _llm_rerank(self, query: str, documents: List[str]) -> List[float]:
        """LLM API 评分 (zero-shot) — 作为 Cross-Encoder 不可用时的 fallback"""
        doc_texts = ""
        for i, doc in enumerate(documents):
            doc_texts += f"[{i}] {doc[:200]}...\n\n"

        prompt = f"""请评估以下文档与查询的相关性，为每个文档打分(0-10)。

查询: {query}

文档列表:
{doc_texts}

请输出JSON数组，每个元素是一个数字(0-10): 例如: [8, 3, 9, 1, 5]
"""

        try:
            response = self.llm.invoke(prompt)
            import re, json
            text = response.content

            try:
                scores = json.loads(text.strip())
                if isinstance(scores, list):
                    return [float(s) for s in scores[:len(documents)]]
            except json.JSONDecodeError:
                pass

            numbers = re.findall(r'\b(\d+(?:\.\d+)?)\b', text)
            scores = [float(n) for n in numbers[:len(documents)]]
            return scores if scores else [0] * len(documents)
        except Exception as e:
            logger.error("LLM 重排序失败: %s", e)
            return self._simple_rerank(query, documents)

    def _simple_rerank(self, query: str, documents: List[str]) -> List[float]:
        """关键词 Jaccard 相似度 — 最终 fallback, 不依赖任何外部服务"""
        import re
        query_keywords = set(re.findall(r'[一-鿿\w]+', query.lower()))

        scores = []
        for doc in documents:
            doc_lower = doc.lower()
            doc_keywords = set(re.findall(r'[一-鿿\w]+', doc_lower))
            intersection = query_keywords & doc_keywords
            union = query_keywords | doc_keywords
            score = len(intersection) / max(1, len(union))
            scores.append(score)

        return scores
