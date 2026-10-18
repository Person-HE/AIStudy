"""ai_core：唯一 AI 出口（T-007）。

对外仅暴露 call_llm 与少量类型/测试钩子；不实现业务决策逻辑。
"""
from app.ai_core.llm import (
    HttpTransport,
    LLMStream,
    LLMTransport,
    call_llm,
    reset_circuit,
    set_transport,
)
from app.ai_core.schemas import (
    JUDGE_PURPOSES,
    LLMResponse,
    LLMTimeout,
    LLMUnavailable,
    Purpose,
    TransportResult,
)

__all__ = [
    "call_llm",
    "Purpose",
    "LLMResponse",
    "LLMStream",
    "LLMTransport",
    "HttpTransport",
    "LLMTimeout",
    "LLMUnavailable",
    "TransportResult",
    "JUDGE_PURPOSES",
    "set_transport",
    "reset_circuit",
]
