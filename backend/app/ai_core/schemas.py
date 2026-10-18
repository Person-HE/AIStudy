"""ai_core 结构化输出与用途枚举（T-007 规则 1/4/7）。

- Purpose：8 项用途，与 ai_call_log.purpose 的 CHECK 枚举严格一致（domain-model §2）。
- LLMResponse：非流式调用结果载体（text + 可选 parsed schema 对象）。
- TransportResult：传输层单次返回（文本 + token 用量），供 ai_call_log 记账。
- LLMTimeout / LLMUnavailable：transport 层抛出的两类失败，call_llm 据此分流错误码
  （error §3 + 第 2 轮 B7 回改：超时→AI_TIMEOUT#22，不可达→AI_UNAVAILABLE#21）。
- JUDGE_PURPOSES：判定/决策类，必须带 schema（architecture §4.2 + constitution 二.3）。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any, Type, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class Purpose(str, Enum):
    """8 用途；继承 str 便于直接拼入 prompt 路径与 ai_call_log.purpose。"""

    DIAGNOSE = "diagnose"
    DECOMPOSE = "decompose"
    EXPAND = "expand"
    LESSON = "lesson"
    JUDGE = "judge"
    RETUNE = "retune"
    MONITOR = "monitor"
    QA = "qa"


# 判定/决策类：调用必须带 schema（constitution 二.3：结构化校验强制）
JUDGE_PURPOSES = frozenset(
    {Purpose.JUDGE, Purpose.RETUNE, Purpose.MONITOR, Purpose.DIAGNOSE}
)


class LLMTimeout(Exception):
    """单轮请求超时（error §4：非流式 30s / SSE 首字 5s）。call_llm 据此→AI_TIMEOUT(#22)。"""


class LLMUnavailable(Exception):
    """不可达 / 非超时传输错误。call_llm 据此→AI_UNAVAILABLE(#21)。"""


@dataclass
class TransportResult:
    """传输层单次返回：完整文本 + 可选 token 用量。"""

    text: str
    tokens_in: int | None = None
    tokens_out: int | None = None


@dataclass
class LLMResponse:
    """非流式调用结果。parsed 仅在传入 schema 时非空。"""

    text: str
    parsed: BaseModel | None = None


def extract_json(text: str) -> dict[str, Any]:
    """从模型文本中稳妥抽取 JSON 对象（容忍 ```json 围栏 / 前后杂文 / 首行说明）。"""
    s = text.strip()
    if s.startswith("```"):
        # 去掉首行 ```json 与末行 ```
        s = s.split("\n", 1)[1] if "\n" in s else s[3:]
        if s.endswith("```"):
            s = s[:-3]
        s = s.strip()
    start = s.find("{")
    end = s.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("响应中未找到 JSON 对象")
    return json.loads(s[start : end + 1])


def parse_model(text: str, model: Type[T]) -> T:
    """将模型文本解析为 pydantic model；失败抛 ValueError/ValidationError（经 extract_json 上抛）。"""
    return model.model_validate(extract_json(text))


__all__ = [
    "Purpose",
    "JUDGE_PURPOSES",
    "LLMTimeout",
    "LLMUnavailable",
    "TransportResult",
    "LLMResponse",
    "extract_json",
    "parse_model",
    "ValidationError",
]
