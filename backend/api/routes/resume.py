"""简历优化 API 路由"""

from fastapi import APIRouter, HTTPException, UploadFile, File
from ...models.schemas import ResumeOptimizeRequest
from ...agents.orchestrator import orchestrator
from ...utils.logger import setup_logger
import io

logger = setup_logger(__name__)

router = APIRouter(prefix="/api/resume", tags=["简历优化"])


def extract_text_from_file(file: UploadFile) -> str:
    """从上传文件中提取文本"""
    content = file.file.read()
    filename = (file.filename or "").lower()

    if filename.endswith(".pdf"):
        try:
            import pdfplumber
            text_parts = []
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                for page in pdf.pages:
                    t = page.extract_text()
                    if t:
                        text_parts.append(t)
            result = "\n".join(text_parts)
            if not result.strip():
                raise HTTPException(400, "PDF 无文本层，可能是扫描件或图片PDF，请复制粘贴文本")
            return result
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(400, f"PDF 解析失败: {str(e)[:100]}")

    elif filename.endswith(".docx"):
        try:
            from docx import Document
            doc = Document(io.BytesIO(content))
            text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
            if not text.strip():
                raise HTTPException(400, "Word 文档内容为空或仅含图片")
            return text
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(400, f"Word 解析失败 (仅支持 .docx): {str(e)[:100]}")

    elif filename.endswith(".doc"):
        raise HTTPException(400, "不支持旧版 .doc 格式，请用 Word 另存为 .docx 后上传")

    elif filename.endswith(".txt") or filename.endswith(".md"):
        text = content.decode("utf-8", errors="replace")
        if not text.strip():
            raise HTTPException(400, "文件内容为空")
        return text

    else:
        raise HTTPException(400, f"不支持的文件格式: .{filename.split('.')[-1]}，支持 PDF / DOCX / TXT")


@router.post("/upload")
async def upload_resume(file: UploadFile = File(...)):
    """上传简历文件 (PDF/Word/TXT)，返回提取的文本"""
    logger.info(f"收到文件上传: {file.filename}")
    text = extract_text_from_file(file)
    return {"filename": file.filename, "text": text, "length": len(text)}


@router.post("/optimize")
async def optimize_resume(req: ResumeOptimizeRequest):
    """
    上传简历和JD，启动简历优化流程

    流程：解析简历 → 分析JD → RAG检索 → 差距分析 → 重写 → 事实校验 → 人工审核

    返回两种状态：
    - waiting_user: 重写完成，等待用户审核。包含 rewrites 和 gap_analysis
    - completed: 匹配度 ≥ 70 无严重问题，跳过重写直接完成
    """
    logger.info("收到简历优化请求")

    result = orchestrator.start_resume_optimization(
        resume_text=req.resume_text,
        job_description=req.job_description,
        target_company=req.target_company or "",
    )

    if result.get("status") == "error":
        raise HTTPException(status_code=500, detail=result.get("error"))

    # 直接返回 dict，让 FastAPI 自动序列化
    return result


@router.post("/optimize/{session_id}/feedback")
async def submit_feedback(session_id: str, feedback: str = "approve"):
    """
    用户对重写结果提交反馈

    - feedback="approve": 接受修改，生成最终结果
    - feedback="revise": 不满意，触发重新修改
    """
    logger.info("收到用户反馈: session=%s, feedback=%s", session_id, feedback)

    result = orchestrator.resume_optimization_with_feedback(
        session_id=session_id,
        user_feedback=feedback,
    )

    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])

    return result


@router.get("/session/{session_id}")
async def get_session(session_id: str):
    """查询会话状态"""
    state = orchestrator.get_session_state(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return state
