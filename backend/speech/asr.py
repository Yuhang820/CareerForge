"""
语音交互模块 — Whisper Flow
ASR: OpenAI Whisper (faster-whisper) 流式语音识别
TTS: Microsoft Edge TTS 语音合成
传输: WebSocket + PCM 音频分片

Whisper Flow 数据流:
  浏览器麦克风 → MediaRecorder → WebSocket PCM chunks
  → Whisper 流式转写 → 面试 Agent 评分
  → Edge TTS 语音合成 → WebSocket → 浏览器扬声器
"""

import io
import wave
import tempfile
import os
from typing import Optional, Callable
from ..utils.config import ASR_MODEL, TTS_MODEL, SAMPLE_RATE
from ..utils.logger import setup_logger

logger = setup_logger(__name__)


# ── ASR: Whisper 语音识别 ──────────────────────────────

class WhisperASR:
    """
    Whisper 流式语音识别引擎

    使用 faster-whisper (CTranslate2) 实现高效本地推理，
    支持流式转写和 VAD 语音活动检测。
    """

    def __init__(
        self,
        model_size: str = "base",
        device: str = "cpu",
        compute_type: str = "int8",
    ):
        """
        Args:
            model_size: 模型大小 tiny/base/small/medium/large
            device: cpu / cuda
            compute_type: int8 / float16 / float32
        """
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = None
        logger.info("Whisper ASR 初始化: model=%s, device=%s", model_size, device)

    def load_model(self):
        """懒加载 Whisper 模型（首次调用时加载，不阻塞启动）"""
        if self._model is not None:
            return
        try:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
            logger.info("Whisper 模型加载成功: %s", self.model_size)
        except ImportError:
            logger.warning("faster-whisper 未安装，回退到 openai-whisper")
            self._load_openai_whisper()
        except Exception as e:
            logger.error("Whisper 模型加载失败: %s", e)
            self._model = _MockASR()

    def _load_openai_whisper(self):
        """回退方案：openai-whisper"""
        try:
            import whisper
            self._model = whisper.load_model(self.model_size)
            logger.info("openai-whisper 模型加载成功: %s", self.model_size)
        except ImportError:
            logger.warning("whisper 未安装，使用模拟 ASR")
            self._model = _MockASR()

    def transcribe_file(self, audio_path: str, language: str = "zh") -> str:
        """
        转写音频文件

        Args:
            audio_path: WAV 音频文件路径
            language: 语言代码

        Returns:
            识别文本
        """
        self.load_model()

        if isinstance(self._model, _MockASR):
            return self._model.transcribe(b"")

        try:
            from faster_whisper import WhisperModel

            if isinstance(self._model, WhisperModel):
                segments, info = self._model.transcribe(
                    audio_path,
                    language=language,
                    beam_size=5,
                    vad_filter=True,        # VAD 过滤静音段
                )
                text = " ".join(seg.text for seg in segments)
                logger.info("Whisper 转写完成: %d 字符, 语言=%s", len(text), info.language)
                return text
            else:
                # openai-whisper fallback
                result = self._model.transcribe(audio_path, language=language)
                return result["text"]

        except Exception as e:
            logger.error("Whisper 转写失败: %s", e)
            return ""

    def transcribe_bytes(
        self,
        audio_bytes: bytes,
        language: str = "zh",
    ) -> str:
        """
        转写音频数据（支持浏览器录音格式：webm/mp3/wav）

        Args:
            audio_bytes: 原始音频字节
            language: 语言代码

        Returns:
            识别文本
        """
        self.load_model()

        # 写入临时文件，让 Whisper 自动检测格式
        suffix = ".webm"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            f.write(audio_bytes)
            temp_path = f.name

        try:
            return self.transcribe_file(temp_path, language)
        finally:
            os.unlink(temp_path)

    def _pcm_to_wav(self, pcm_data: bytes, sample_rate: int) -> bytes:
        """将原始 PCM 数据封装为 WAV 格式"""
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)           # 单声道
            wf.setsampwidth(2)           # 16-bit
            wf.setframerate(sample_rate)
            wf.writeframes(pcm_data)
        return buf.getvalue()


class _MockASR:
    """模拟 ASR（无需安装模型时的开发调试用）"""
    def transcribe(self, _) -> str:
        return "（模拟语音识别结果 — 请安装 faster-whisper）"


# ── TTS: DashScope CosyVoice 语音合成 ──────────────────

class DashScopeTTS:
    """
    DashScope Sambert 语音合成

    阿里云自然度最高的中文 TTS，支持多种音色。
    使用 DashScope Key 调用，返回 MP3 音频，失败自动回退 Edge TTS。
    """

    API_URL = "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-to-speech/stream-synthesis"
    VOICES = {
        "female_gentle": "zhichu",       # 女声 知厨
        "male_professional": "zhixiang",  # 男声 知祥
        "female_lively": "zhitian",       # 女声 知甜
        "male_deep": "zhigui",            # 男声 知柜
    }

    def __init__(self, api_key: str = "", voice: str = "male_professional"):
        self.api_key = api_key
        self.voice = voice
        logger.info("DashScope TTS init: voice=%s", voice)

    async def synthesize(self, text: str) -> bytes:
        """
        DashScope Sambert 语音合成

        Args:
            text: 要合成的文本

        Returns:
            MP3 音频字节, 失败时回退 Edge TTS
        """
        import aiohttp

        voice_name = self.VOICES.get(self.voice, "zhixiang")

        payload = {
            "model": f"sambert-{voice_name}-v1",
            "input": {"text": text},
            "parameters": {
                "format": "mp3",
                "sample_rate": 48000,
                "volume": 50,
                "rate": 1.0,
                "pitch": 1.0,
            },
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(self.API_URL, json=payload, headers=headers) as resp:
                    data = await resp.json()

                # DashScope TTS 返回格式: {output: {audio: "base64..."}} 或 {output: {audio_url: "..."}}
                output = data.get("output", {})
                if "audio" in output:
                    import base64
                    audio_bytes = base64.b64decode(output["audio"])
                    logger.info("DashScope TTS: %d chars -> %d bytes", len(text), len(audio_bytes))
                    return audio_bytes

                if "audio_url" in output:
                    async with session.get(output["audio_url"]) as audio_resp:
                        audio_bytes = await audio_resp.read()
                        logger.info("DashScope TTS (url): %d chars -> %d bytes", len(text), len(audio_bytes))
                        return audio_bytes

                logger.error("DashScope TTS failed: %s", data.get("message", str(data)[:200]))
                return await self._fallback_edge_tts(text)

        except Exception as e:
            logger.error("DashScope TTS exception: %s, fallback EdgeTTS", e)
            return await self._fallback_edge_tts(text)

    async def _fallback_edge_tts(self, text: str) -> bytes:
        """回退到 Edge TTS"""
        try:
            import edge_tts
            communicate = edge_tts.Communicate(text, "zh-CN-XiaoxiaoNeural", rate="+0%")
            chunks = []
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    chunks.append(chunk["data"])
            return b"".join(chunks)
        except Exception:
            return b""

    def synthesize_sync(self, text: str) -> bytes:
        """同步版 TTS"""
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(self.synthesize(text))
        finally:
            loop.close()


# ── 全局单例 ─────────────────────────────────────────

from ..utils.config import DASHSCOPE_API_KEY
asr_engine = WhisperASR(model_size=ASR_MODEL)
tts_engine = DashScopeTTS(api_key=DASHSCOPE_API_KEY, voice="male_professional")
