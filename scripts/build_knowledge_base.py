"""
知识库构建脚本
将 data/knowledge_base/ 下的文档向量化存入 ChromaDB

运行: python scripts/build_knowledge_base.py
"""

import sys
import os
from pathlib import Path

# 添加 backend 到 path
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.rag.chunker import SemanticChunker
from backend.utils.config import (
    CHROMA_PERSIST_DIR, VECTOR_COLLECTION_NAME,
    KB_DIR, DASHSCOPE_API_KEY, EMBEDDING_MODEL,
)
from backend.utils.logger import setup_logger

logger = setup_logger(__name__)


def build():
    """构建向量知识库"""
    logger.info("开始构建知识库...")

    # 收集所有知识文档
    all_docs = []
    for ext in ["*.md", "*.txt", "*.rst"]:
        for f in KB_DIR.rglob(ext):
            logger.info("处理: %s", f.name)
            text = f.read_text(encoding="utf-8")
            # 用语义分块器切分
            chunker = SemanticChunker()
            chunks = chunker.chunk_document(
                text,
                metadata={
                    "source": str(f.relative_to(KB_DIR.parent)),
                    "category": f.parent.name,
                }
            )
            all_docs.extend(chunks)

    logger.info("共 %d 个文档片段", len(all_docs))

    if not all_docs:
        logger.warning("没有找到知识文档！")
        return

    # 构建向量库
    from langchain_chroma import Chroma
    from langchain_community.embeddings import DashScopeEmbeddings

    embeddings = DashScopeEmbeddings(
        model=EMBEDDING_MODEL,
        dashscope_api_key=DASHSCOPE_API_KEY,
    )

    db = Chroma.from_documents(
        documents=all_docs,
        embedding=embeddings,
        persist_directory=CHROMA_PERSIST_DIR,
        collection_name=VECTOR_COLLECTION_NAME,
    )

    logger.info("Knowledge base built: %s", CHROMA_PERSIST_DIR)
    logger.info("  文档数: %d", len(all_docs))


if __name__ == "__main__":
    build()
