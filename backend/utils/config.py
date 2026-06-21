"""
全局配置中心
支持环境变量覆盖，本地开发用 .env 文件
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env
load_dotenv(Path(__file__).parent.parent.parent / ".env")

# ── 项目路径 ────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
KB_DIR = DATA_DIR / "knowledge_base"
SAMPLE_RESUMES_DIR = DATA_DIR / "sample_resumes"
SAMPLE_JDS_DIR = DATA_DIR / "sample_jds"

# ── LLM 配置 ────────────────────────────────────────────
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "dashscope")  # dashscope / openai / deepseek

# 通义千问 (DashScope)
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
DASHSCOPE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
QWEN_MODEL = os.getenv("QWEN_MODEL", "qwen-plus")          # 主力模型
QWEN_FAST_MODEL = os.getenv("QWEN_FAST_MODEL", "qwen-turbo")  # 快速任务

# DeepSeek
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

# OpenAI 兼容接口
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

# ── Embedding 配置 ─────────────────────────────────────
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "dashscope")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-v3")

# ── 向量库配置 ─────────────────────────────────────────
VECTOR_DB_PROVIDER = os.getenv("VECTOR_DB_PROVIDER", "chromadb")  # chromadb / milvus / qdrant
CHROMA_PERSIST_DIR = str(DATA_DIR / "vectordb")
VECTOR_COLLECTION_NAME = "careerforge_knowledge"

# ── 知识图谱配置 ───────────────────────────────────────
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")

# ── RAG 配置 ───────────────────────────────────────────
RAG_TOP_K_RETRIEVAL = int(os.getenv("RAG_TOP_K", "10"))
RAG_TOP_K_RERANK = int(os.getenv("RAG_RERANK_TOP_K", "5"))
RAG_SIMILARITY_THRESHOLD = float(os.getenv("RAG_SIMILARITY_THRESHOLD", "0.65"))
RAG_CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "512"))
RAG_CHUNK_OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "64"))

# ── 语音配置 ───────────────────────────────────────────
ASR_MODEL = os.getenv("ASR_MODEL", "base")             # Whisper: tiny/base/small/medium/large
TTS_MODEL = os.getenv("TTS_MODEL", "edgetts")          # edgetts / cosyvoice
SAMPLE_RATE = int(os.getenv("SAMPLE_RATE", "16000"))

# ── 面试配置 ───────────────────────────────────────────
INTERVIEW_DEFAULT_QUESTIONS = int(os.getenv("INTERVIEW_DEFAULT_QUESTIONS", "10"))
INTERVIEW_MAX_QUESTIONS = int(os.getenv("INTERVIEW_MAX_QUESTIONS", "20"))
ELO_INITIAL_RATING = int(os.getenv("ELO_INITIAL_RATING", "1500"))
ELO_K_FACTOR = int(os.getenv("ELO_K_FACTOR", "32"))

# ── 应用配置 ───────────────────────────────────────────
DEBUG = os.getenv("DEBUG", "true").lower() == "true"
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8080"))
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
