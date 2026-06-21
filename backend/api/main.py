"""
CareerForge API 入口
FastAPI 应用主文件
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from contextlib import asynccontextmanager

from .routes import resume, interview
from ..utils.config import API_HOST, API_PORT, CORS_ORIGINS, DEBUG
from ..utils.logger import setup_logger

logger = setup_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    logger.info("CareerForge AI starting...")
    # 可以在这里初始化数据库连接、加载模型等
    yield
    logger.info("CareerForge AI shutting down")


app = FastAPI(
    title="CareerForge AI",
    description="一站式AI求职赋能平台 — 简历优化 + 模拟面试",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(resume.router)
app.include_router(interview.router)


@app.get("/")
async def root():
    return {
        "service": "CareerForge AI",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy", "services": ["resume_optimization", "interview_simulation"]}


@app.get("/api/tts")
async def text_to_speech(text: str):
    """文字转语音（供前端面试模块调用）"""
    from ..speech.asr import tts_engine
    audio = await tts_engine.synthesize(text)
    if not audio:
        raise HTTPException(500, "TTS failed")
    return Response(content=audio, media_type="audio/mpeg")


# ── 直接运行入口 ──────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "backend.api.main:app",
        host=API_HOST,
        port=API_PORT,
        reload=DEBUG,
    )
