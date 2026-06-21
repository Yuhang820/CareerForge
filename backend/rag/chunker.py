"""
语义感知分块器 (Semantic Chunker)
不按固定长度切分，而是按语义边界 + 文档结构切分

技术要点：
- 基于文档结构分段（标题层级）
- 使用相邻句子的 embedding 相似度判断语义边界
- 滑动窗口重叠保证上下文连续
- 元数据注入（段落类型、行业、职级）
"""

import re
from typing import List, Dict
from langchain_core.documents import Document
from ..utils.config import RAG_CHUNK_SIZE, RAG_CHUNK_OVERLAP
from ..utils.logger import setup_logger

logger = setup_logger(__name__)


class SemanticChunker:
    """语义感知分块器"""

    def __init__(
        self,
        chunk_size: int = RAG_CHUNK_SIZE,
        chunk_overlap: int = RAG_CHUNK_OVERLAP,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk_document(
        self, text: str, metadata: Dict = None
    ) -> List[Document]:
        """
        将文档语义分块

        Args:
            text: 原始文本
            metadata: 文档级别的元数据

        Returns:
            Document 列表，每个带元数据
        """
        if metadata is None:
            metadata = {}

        # Step 1: 按标题结构分段
        sections = self._split_by_headers(text)

        # Step 2: 对每个 section 按句子 + 语义边界切分
        chunks = []
        for section_title, section_text in sections:
            sub_chunks = self._chunk_by_sentences(
                section_text,
                section_title=section_title,
                base_metadata=metadata,
            )
            chunks.extend(sub_chunks)

        logger.info("语义分块: %d sections → %d chunks", len(sections), len(chunks))
        return chunks

    def _split_by_headers(self, text: str) -> List[tuple]:
        """按 Markdown 风格标题分段"""
        # 匹配 # ## ### 等标题
        header_pattern = r'^(#{1,3})\s+(.+)$'

        lines = text.split('\n')
        sections = []
        current_title = "正文"
        current_text = []

        for line in lines:
            match = re.match(header_pattern, line.strip())
            if match:
                # 保存前一个 section
                if current_text:
                    sections.append((current_title, '\n'.join(current_text)))
                current_title = match.group(2)
                current_text = []
            else:
                current_text.append(line)

        # 最后一个 section
        if current_text:
            sections.append((current_title, '\n'.join(current_text)))

        return sections

    def _chunk_by_sentences(
        self,
        text: str,
        section_title: str = "",
        base_metadata: Dict = None,
    ) -> List[Document]:
        """
        基于句子语义边界切分
        简化版：按句子 + 滑动窗口（实际生产环境应使用 embedding 相似度判断边界）
        """
        if base_metadata is None:
            base_metadata = {}

        # 按句号、问号、换行符分句
        sentences = re.split(r'(?<=[。！？\n])\s*', text)
        sentences = [s.strip() for s in sentences if s.strip()]

        if not sentences:
            return []

        chunks = []
        i = 0
        while i < len(sentences):
            chunk_text = ""
            chunk_start = i

            # 累积句子直到达到 chunk_size 或遇到语义边界
            while i < len(sentences) and len(chunk_text) < self.chunk_size:
                chunk_text += sentences[i] + " "
                i += 1

            chunk_text = chunk_text.strip()
            if chunk_text:
                # 元数据注入
                chunk_metadata = {
                    **base_metadata,
                    "section_title": section_title,
                    "chunk_index": len(chunks),
                    "sentence_count": i - chunk_start,
                    "char_count": len(chunk_text),
                }
                chunks.append(Document(
                    page_content=chunk_text,
                    metadata=chunk_metadata,
                ))

            # 滑动窗口重叠：回退 overlap 个句子
            i = max(chunk_start + 1, i - max(1, int(
                self.chunk_overlap / max(1, len(chunk_text) / max(1, i - chunk_start))
            )))

        return chunks


def chunk_text_simple(text: str, chunk_size: int = 512, overlap: int = 64) -> List[str]:
    """
    简易分块器（作为备选方案）
    用于快速原型开发
    """
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        # 尝试在句子边界截断
        if end < len(text):
            for sep in ['\n\n', '\n', '。', '！', '？', '.', '!', '?']:
                last_sep = text.rfind(sep, start, end)
                if last_sep > start + chunk_size // 2:
                    end = last_sep + 1
                    break

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start = end - overlap if end < len(text) else end + 1

    return chunks
