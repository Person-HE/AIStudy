"""ai_core 客户端（T-007）：唯一 AI 出口。

职责边界：仅做「模型调用 + 超时/重试/熔断 + 结构化校验 + ai_call_log 落库 + 用户数据包裹」，
**不实现任何业务决策逻辑**（决策点①~⑧由各域实现，见 architecture §4.2 与交互契约）。

错误分流（error §3 + 第 2 轮 B7 回改 D7）：
- 单轮超时 → AI_TIMEOUT(#22, 504)
- 不可达 / 重试后仍失败 / 熔断期间 → AI_UNAVAILABLE(#21, 503)
- 结构化校验失败（重试 1 次仍坏） → AI_OUTPUT_INVALID(#23, 502)，不落业务数据

红线依据：constitution 二.1/二.3/二.4/二.7、security §6、architecture §4.2、error §3/§4。
"""
from __future__ import annotations

import asyncio
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Protocol, Type, runtime_checkable

import httpx
from pydantic import BaseModel, ValidationError

from app.ai_core.schemas import (
    JUDGE_PURPOSES,
    LLMResponse,
    LLMTimeout,
    LLMUnavailable,
    Purpose,
    TransportResult,
    extract_json,
)
from app.ai_core.templates import load_system_prompt, wrap_user_data
from app.config import settings
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

# 超时矩阵（error §4）
NONSTREAM_TIMEOUT = 30.0
# lesson 产出类型化原文/视觉语义分镜（大结构化 JSON）：真实运行测得单轮 >30s，
# purpose 级放宽到 120s（其余用途维持 30s 全局口径不变）。
PURPOSE_NONSTREAM_TIMEOUT: dict[str, float] = {"lesson": 120.0}
# 推理模型会把输出预算耗在思考上：长结构化输出必须显式给足 max_tokens，
# 否则响应在 JSON 中途被截断（真实故障：分镜写到场景 3 半截断流）。
PURPOSE_MAX_TOKENS: dict[str, int] = {"lesson": 8192}
FIRST_BYTE_TIMEOUT = 5.0
RETRY_BACKOFF = 1.0
CIRCUIT_OPEN_SECONDS = 60.0
_MAX_ATTEMPTS = 2  # 非流式 30s + 1 次退避 1s（error §4）

# 熔断状态（单进程内存；v1 单机单用户）
_circuit_open_until: float = 0.0

# 测试可注入假 transport；None 时按 settings 构造真实 HttpTransport
_transport_override: "LLMTransport | None" = None


# --------------------------------------------------------------------------- #
# 传输层（transport）
# --------------------------------------------------------------------------- #
@runtime_checkable
class LLMTransport(Protocol):
    """模型传输协议：complete 返回完整文本，stream 逐块产出文本。

    失败约定：超时抛 LLMTimeout，其他传输错误抛 LLMUnavailable。
    """

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False,
        max_tokens: int | None = None,
    ) -> TransportResult: ...

    def stream(
        self, messages: list[dict[str, str]], *, first_byte_timeout: float
    ) -> AsyncIterator[str]: ...


class HttpTransport:
    """OpenAI 兼容 chat/completions 传输（CLOUD 带 key，LOCAL 不校验 key）。"""

    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._key = api_key
        self._model = model

    def _headers(self) -> dict[str, str]:
        if not self._key:
            return {}
        return {"Authorization": f"Bearer {self._key}"}

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False,
        max_tokens: int | None = None,
    ) -> TransportResult:
        body: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "stream": False,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(self._url, headers=self._headers(), json=body)
        except httpx.TimeoutException as exc:
            raise LLMTimeout(str(exc)) from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailable(str(exc)) from exc
        if resp.status_code != 200:
            raise LLMUnavailable(f"HTTP {resp.status_code}")
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        return TransportResult(
            text=content,
            tokens_in=usage.get("prompt_tokens"),
            tokens_out=usage.get("completion_tokens"),
        )

    async def stream(
        self, messages: list[dict[str, str]], *, first_byte_timeout: float
    ) -> AsyncIterator[str]:
        timeout = httpx.Timeout(first_byte_timeout, read=first_byte_timeout)
        body = {"model": self._model, "messages": messages, "stream": True}
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream(
                    "POST", self._url, headers=self._headers(), json=body
                ) as resp:
                    if resp.status_code != 200:
                        raise LLMUnavailable(f"HTTP {resp.status_code}")
                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        payload = line[len("data:") :].strip()
                        if payload == "[DONE]":
                            return
                        try:
                            obj = json.loads(payload)
                        except json.JSONDecodeError:
                            continue
                        delta = obj.get("choices", [{}])[0].get("delta", {})
                        piece = delta.get("content")
                        if piece:
                            yield piece
        except httpx.TimeoutException as exc:
            raise LLMTimeout(str(exc)) from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailable(str(exc)) from exc


# --------------------------------------------------------------------------- #
# 熔断 / transport 选择
# --------------------------------------------------------------------------- #
def _circuit_open() -> bool:
    return time.monotonic() < _circuit_open_until


def _open_circuit() -> None:
    global _circuit_open_until
    _circuit_open_until = time.monotonic() + CIRCUIT_OPEN_SECONDS


def _close_circuit() -> None:
    global _circuit_open_until
    _circuit_open_until = 0.0


def reset_circuit() -> None:
    """测试用：复位熔断状态。"""
    _close_circuit()


def set_transport(transport: "LLMTransport | None") -> None:
    """测试注入假 transport；传 None 恢复默认真实 transport。"""
    global _transport_override
    _transport_override = transport


def _get_transport() -> LLMTransport:
    if _transport_override is not None:
        return _transport_override
    backend = settings.ai_backend
    key = settings.ai_api_key if backend == "CLOUD" else ""
    base = settings.ai_base_url or "http://localhost:11434/v1"
    return HttpTransport(base, key, settings.ai_model)


# --------------------------------------------------------------------------- #
# 消息构建 + 落库
# --------------------------------------------------------------------------- #
def _build_messages(
    purpose: Purpose, messages: list[dict[str, str]]
) -> list[dict[str, str]]:
    """组装完整消息：系统模板(+安全声明) + 用户内容以 USER_DATA 包裹。"""
    out: list[dict[str, str]] = [
        {"role": "system", "content": load_system_prompt(purpose)}
    ]
    for m in messages:
        role = m.get("role", "user")
        content = m.get("content", "")
        if role == "user":
            content = wrap_user_data(content)
        out.append({"role": role, "content": content})
    return out


def _coerce_purpose(p: Purpose | str) -> Purpose:
    return p if isinstance(p, Purpose) else Purpose(p)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _log(
    purpose: Purpose,
    *,
    ok: bool,
    latency_ms: int,
    error_code: str | None = None,
    tokens_in: int | None = None,
    tokens_out: int | None = None,
) -> None:
    """ai_call_log 每次调用落库（constitution 二.4）；不记 prompt 全文。"""
    from app.core import db

    backend = "cloud" if settings.ai_backend == "CLOUD" else "local"
    await db.execute(
        """INSERT INTO ai_call_log
           (user_id, purpose, model, backend, latency_ms, tokens_in, tokens_out,
            ok, error_code, created_at, deleted_at)
           VALUES (:user_id, :purpose, :model, :backend, :latency_ms, :tokens_in,
                   :tokens_out, :ok, :error_code, :created_at, NULL)""",
        {
            "purpose": purpose.value,
            "model": settings.ai_model,
            "backend": backend,
            "latency_ms": latency_ms,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "ok": 1 if ok else 0,
            "error_code": error_code,
            "created_at": _utc_now(),
        },
    )


# --------------------------------------------------------------------------- #
# 传输层重试（超时 +1 退避 1s；不可用重试 1 次）→ 耗尽分流错误码
# --------------------------------------------------------------------------- #
async def _attempt_loop(
    transport: LLMTransport, full: list[dict[str, str]], *, json_mode: bool,
    timeout: float = NONSTREAM_TIMEOUT, max_tokens: int | None = None,
) -> TransportResult:
    last: Exception | None = None
    for attempt in range(_MAX_ATTEMPTS):
        try:
            return await transport.complete(
                full, timeout=timeout, json_mode=json_mode, max_tokens=max_tokens
            )
        except LLMTimeout as exc:
            last = exc
            if attempt < _MAX_ATTEMPTS - 1:
                await asyncio.sleep(RETRY_BACKOFF)
            else:
                raise AppError(ErrorCode.AI_TIMEOUT) from exc
        except LLMUnavailable as exc:
            last = exc
            if attempt < _MAX_ATTEMPTS - 1:
                await asyncio.sleep(RETRY_BACKOFF)
            else:
                raise AppError(ErrorCode.AI_UNAVAILABLE) from exc
    raise AppError(ErrorCode.AI_UNAVAILABLE) from last


# --------------------------------------------------------------------------- #
# 对外入口
# --------------------------------------------------------------------------- #
class LLMStream:
    """流式调用结果载体；用 `async for chunk in stream` 逐块消费。"""

    def __init__(self, gen: AsyncIterator[str]) -> None:
        self._gen = gen

    def __aiter__(self) -> AsyncIterator[str]:
        return self._gen


async def call_llm(
    purpose: Purpose | str,
    messages: list[dict[str, str]],
    *,
    stream: bool = False,
    schema: "type[BaseModel] | None" = None,
) -> "LLMResponse | LLMStream":
    """唯一 AI 调用入口（T-007 规则 1）。

    - purpose：8 枚举之一。
    - stream=True 返回 LLMStream（逐块文本）；否则返回 LLMResponse。
    - schema：pydantic model；判定/决策类用途（JUDGE_PURPOSES）强制要求传入。
    """
    p = _coerce_purpose(purpose)
    # 判定/决策类 schema 强制仅约束非流式通道：流式（token 直通）不解析结构，
    # 无「结构化输出可校验」的对象（T-052 对话检追问为流式引导，无 schema 面）。
    if not stream and p in JUDGE_PURPOSES and schema is None:
        raise ValueError(
            f"判定/决策类用途 {p.value} 必须传入 schema（constitution 二.3：结构化校验强制）"
        )
    if stream:
        return LLMStream(_stream_run(p, messages))
    return await _complete_run(p, messages, schema)


async def _complete_run(
    purpose: Purpose,
    messages: list[dict[str, str]],
    schema: "type[BaseModel] | None",
) -> LLMResponse:
    if _circuit_open():
        await _log(purpose, ok=False, latency_ms=0, error_code="AI_UNAVAILABLE")
        raise AppError(ErrorCode.AI_UNAVAILABLE)
    full = _build_messages(purpose, messages)
    transport = _get_transport()
    start = time.perf_counter()
    timeout = PURPOSE_NONSTREAM_TIMEOUT.get(purpose.value, NONSTREAM_TIMEOUT)
    try:
        max_tokens = PURPOSE_MAX_TOKENS.get(purpose.value)
        res = await _attempt_loop(
            transport, full, json_mode=(schema is not None), timeout=timeout, max_tokens=max_tokens
        )
        parsed: BaseModel | None = None
        if schema is not None:
            try:
                parsed = schema.model_validate(extract_json(res.text))
            except (ValueError, json.JSONDecodeError, ValidationError):
                # 结构化失败：重试 1 次（重新取文本）后再解析
                res = await _attempt_loop(
                    transport, full, json_mode=True, timeout=timeout, max_tokens=max_tokens
                )
                try:
                    parsed = schema.model_validate(extract_json(res.text))
                except (ValueError, json.JSONDecodeError, ValidationError) as exc:
                    # 诊断留痕：原始响应落盘 + 摘要进错误详情（定位 schema 违规字段用）
                    dbg = Path(tempfile.gettempdir()) / "aistudy_mode_invalid.json"
                    try:
                        dbg.write_text(res.text, encoding="utf-8")
                    except OSError:
                        pass
                    raise AppError(
                        ErrorCode.AI_OUTPUT_INVALID,
                        details={"preview": res.text[-1200:], "reason": str(exc)[:400]},
                    ) from exc
        _close_circuit()
        await _log(
            purpose,
            ok=True,
            latency_ms=int((time.perf_counter() - start) * 1000),
            tokens_in=res.tokens_in,
            tokens_out=res.tokens_out,
        )
        return LLMResponse(text=res.text, parsed=parsed)
    except AppError as exc:
        # 传输层失败：落库 + 开熔断 + 原码抛出
        await _log(
            purpose,
            ok=False,
            latency_ms=int((time.perf_counter() - start) * 1000),
            error_code=exc.code.name,
        )
        if exc.code != ErrorCode.AI_OUTPUT_INVALID:
            # 熔断仅针对 #21/#22 不可达/超时（error-handling.md）；#23 输出不合契约
            # 只落诊断、不开熔断 → session 保持 running 可重 complete
            _open_circuit()
        raise
    except (ValueError, json.JSONDecodeError, ValidationError) as exc:
        # 解析重试后仍失败 → AI_OUTPUT_INVALID，不落业务数据（caller 不继续写库）
        await _log(
            purpose,
            ok=False,
            latency_ms=int((time.perf_counter() - start) * 1000),
            error_code="AI_OUTPUT_INVALID",
        )
        raise AppError(ErrorCode.AI_OUTPUT_INVALID) from exc


async def _stream_run(purpose: Purpose, messages: list[dict[str, str]]) -> AsyncIterator[str]:
    if _circuit_open():
        raise AppError(ErrorCode.AI_UNAVAILABLE)
    full = _build_messages(purpose, messages)
    transport = _get_transport()
    start = time.perf_counter()
    ok = True
    err_code: str | None = None
    try:
        async for chunk in transport.stream(full, first_byte_timeout=FIRST_BYTE_TIMEOUT):
            yield chunk
    except LLMTimeout as exc:
        ok, err_code = False, "AI_TIMEOUT"
        raise AppError(ErrorCode.AI_TIMEOUT) from exc
    except LLMUnavailable as exc:
        ok, err_code = False, "AI_UNAVAILABLE"
        raise AppError(ErrorCode.AI_UNAVAILABLE) from exc
    finally:
        if not ok:
            _open_circuit()
        else:
            _close_circuit()
        await _log(
            purpose,
            ok=ok,
            latency_ms=int((time.perf_counter() - start) * 1000),
            error_code=err_code,
        )


__all__ = [
    "Purpose",
    "LLMResponse",
    "LLMStream",
    "LLMTransport",
    "HttpTransport",
    "call_llm",
    "set_transport",
    "reset_circuit",
]
