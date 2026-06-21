"""
LLM 工厂
支持多模型路由：根据任务复杂度选择不同模型
"""

from langchain_openai import ChatOpenAI
from langchain_core.language_models import BaseChatModel
from .config import (
    DASHSCOPE_API_KEY, DASHSCOPE_BASE_URL,
    QWEN_MODEL, QWEN_FAST_MODEL,
    DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL,
    OPENAI_API_KEY, OPENAI_BASE_URL,
    LLM_PROVIDER,
)
from typing import Optional, Literal

# 任务类型 → 推荐模型策略
TASK_MODEL_MAP = {
    "fast": "fast",        # 简单分类、实体提取 → 快速模型
    "standard": "standard", # 常规任务 → 主力模型
    "complex": "standard",  # 复杂推理 → 主力模型
    "creative": "standard", # 创意生成 → 主力模型
}


def _create_dashscope(model: str, **kwargs) -> ChatOpenAI:
    return ChatOpenAI(
        model=model,
        openai_api_key=DASHSCOPE_API_KEY,
        openai_api_base=DASHSCOPE_BASE_URL,
        temperature=kwargs.get("temperature", 0.3),
        max_tokens=kwargs.get("max_tokens", 2048),
    )


def _create_deepseek(**kwargs) -> ChatOpenAI:
    return ChatOpenAI(
        model=DEEPSEEK_MODEL,
        openai_api_key=DEEPSEEK_API_KEY,
        openai_api_base=DEEPSEEK_BASE_URL,
        temperature=kwargs.get("temperature", 0.3),
        max_tokens=kwargs.get("max_tokens", 2048),
    )


def _create_openai(model: str, **kwargs) -> ChatOpenAI:
    return ChatOpenAI(
        model=model,
        openai_api_key=OPENAI_API_KEY,
        openai_api_base=OPENAI_BASE_URL,
        temperature=kwargs.get("temperature", 0.3),
        max_tokens=kwargs.get("max_tokens", 2048),
    )


def get_llm(
    task_type: Literal["fast", "standard", "complex", "creative"] = "standard",
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
) -> BaseChatModel:
    """
    根据任务类型获取 LLM 实例

    Args:
        task_type: 任务类型 (fast/standard/complex/creative)
        temperature: 温度参数，默认 0.3
        max_tokens: 最大 token 数
    """
    model_tier = TASK_MODEL_MAP.get(task_type, "standard")
    kwargs = {}
    if temperature is not None:
        kwargs["temperature"] = temperature
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens

    if LLM_PROVIDER == "dashscope":
        model = QWEN_FAST_MODEL if model_tier == "fast" else QWEN_MODEL
        return _create_dashscope(model, **kwargs)
    elif LLM_PROVIDER == "deepseek":
        return _create_deepseek(**kwargs)
    elif LLM_PROVIDER == "openai":
        model = "gpt-4o-mini" if model_tier == "fast" else "gpt-4o"
        return _create_openai(model, **kwargs)
    else:
        raise ValueError(f"Unknown LLM provider: {LLM_PROVIDER}")


def get_fast_llm(**kwargs) -> BaseChatModel:
    """获取快速模型（用于简单任务、分类、实体提取）"""
    return get_llm(task_type="fast", temperature=0, **kwargs)


def get_standard_llm(**kwargs) -> BaseChatModel:
    """获取标准模型（主力，用于大多数任务）"""
    return get_llm(task_type="standard", **kwargs)


def get_creative_llm(**kwargs) -> BaseChatModel:
    """获取创意模型（用于内容生成、重写）"""
    return get_llm(task_type="creative", temperature=0.7, **kwargs)
