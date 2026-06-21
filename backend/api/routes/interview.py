"""面试模拟 API 路由"""

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from ...models.schemas import (
    InterviewStartRequest, InterviewAnswerRequest,
    InterviewAnswerResponse, InterviewSession,
)
from ...agents.orchestrator import orchestrator
from ...utils.logger import setup_logger

logger = setup_logger(__name__)

#面试模拟的根 所有端点自动加/api/interview前缀
router = APIRouter(prefix="/api/interview", tags=["面试模拟"])  


@router.post("/start")
async def start_interview(req: InterviewStartRequest):
    """
    启动面试模拟会话

    返回第一个面试问题和会话信息
    """
    logger.info("启动面试: 岗位=%s, 题数=%d", req.job_title, req.question_count)

    result = orchestrator.start_interview(
        job_title=req.job_title,
        company=req.company or "",
        resume_text=req.resume_text or "",
        total_questions=req.question_count,
        interview_mode=req.interview_mode,
    )

    if result.get("status") == "error":
        raise HTTPException(status_code=500, detail=result.get("error"))

    return result


@router.post("/answer")
async def submit_answer(req: InterviewAnswerRequest):
    """
    提交面试作答

    返回评估结果和下一个问题（如果面试未结束）
    """
    logger.info("收到作答: session=%s", req.session_id)

    result = orchestrator.submit_answer(
        session_id=req.session_id,
        answer_text=req.answer_text,
    )

    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])

    return result


@router.get("/session/{session_id}")
async def get_session(session_id: str):
    """查询面试会话状态"""
    state = orchestrator.get_session_state(session_id)
    if state is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return state


@router.websocket("/ws/voice/{session_id}")
async def voice_interview(websocket: WebSocket, session_id: str):
    """
    Whisper Flow 语音面试 WebSocket 端点

    消息协议 (客户端 → 服务端):
      audio_chunk:    发送 PCM 音频块 (base64)
      submit_answer:  提交语音识别后的文本作答
      ping:           心跳

    消息协议 (服务端 → 客户端):
      transcription:  Whisper 实时转写结果
      evaluation:     Agent 评分 + 下一题文本
      tts_audio:      下一题的 TTS 语音 (base64 MP3) + 文本
      pong:           心跳响应
    """
    import base64
    from ...speech.asr import asr_engine, tts_engine

    await websocket.accept()
    logger.info("Whisper Flow 语音连接: %s", session_id)

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type", "")

            if msg_type == "audio_chunk":
                # ── Whisper ASR: 实时转写 ──
                audio_b64 = data.get("audio_base64", "")
                is_final = data.get("is_final", False)

                if audio_b64:
                    audio_bytes = base64.b64decode(audio_b64)

                    if is_final:
                        # 用户说完 → 完整转写
                        text = asr_engine.transcribe_bytes(audio_bytes)
                        await websocket.send_json({
                            "type": "transcription",
                            "text": text,
                            "is_final": True,
                        })
                    else:
                        # 中间音频块 → 可选实时流式转写（快速响应）
                        await websocket.send_json({
                            "type": "transcription",
                            "text": "",
                            "is_final": False,
                        })

            elif msg_type == "submit_answer":
                # ── Agent 评分 + TTS 播报下一题 ──
                answer_text = data.get("text", "")
                result = orchestrator.submit_answer(session_id, answer_text)

                await websocket.send_json({
                    "type": "evaluation",
                    "data": result,
                })

                # 有下一题 → TTS 语音合成
                if result.get("next_question"):
                    q_text = result["next_question"].get("question_text", "")
                    if q_text:
                        tts_audio = await tts_engine.synthesize(q_text)
                        await websocket.send_json({
                            "type": "tts_audio",
                            "text": q_text,
                            "audio_base64": base64.b64encode(tts_audio).decode() if tts_audio else "",
                        })

            elif msg_type == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        logger.info("WebSocket 断开: %s", session_id)
    except Exception as e:
        logger.error("WebSocket 异常: %s", e)
        await websocket.close()
