"""T-007 ai_core 客户端 —— 验收测试。

覆盖 01-scaffold.md T-007 验收：
- 超时→重试→AI_TIMEOUT(#22)；不可达→AI_UNAVAILABLE(#21)
- schema 校验失败第二次仍坏→AI_OUTPUT_INVALID 且不落业务数据
- ai_call_log 8 purpose 可区分；无 prompt 全文字段
- USER_DATA 包裹存在于所有用户内容消息
- 失败熔断：1 次失败后再调用快失败→AI_UNAVAILABLE(#21)
- 判定/决策类用途必须带 schema（constitution 二.3）
- 成功路径落库 ok=1 + parsed 解析
"""
from __future__ import annotations

import json

import pytest
from pydantic import BaseModel

from app.ai_core.llm import (
    LLMStream,
    call_llm,
    reset_circuit,
    set_transport,
)
from app.ai_core.schemas import (
    LLMResponse,
    LLMTimeout,
    LLMUnavailable,
    Purpose,
    TransportResult,
)
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from tests.conftest import UNREACHABLE


class FakeTransport:
    """测试假 transport：可模拟超时/不可达/正常文本/流式块，并捕获收到的消息。"""

    def __init__(self, *, text="ok", json_text='{"ok":true}', fail=None, chunks=None):
        self._text = text
        self._json_text = json_text
        self._fail = fail
        self._chunks = chunks or []
        self.last_messages = None

    async def complete(self, messages, *, timeout, json_mode=False, max_tokens: int | None = None):
        self.last_messages = messages
        if self._fail == "timeout":
            raise LLMTimeout("fake timeout")
        if self._fail == "unavailable":
            raise LLMUnavailable("fake unavailable")
        return TransportResult(text=self._json_text if json_mode else self._text)

    async def stream(self, messages, *, first_byte_timeout):
        if self._fail == "timeout":
            raise LLMTimeout("fake timeout")
        if self._fail == "unavailable":
            raise LLMUnavailable("fake unavailable")
        for c in self._chunks:
            yield c


class OkOut(BaseModel):
    ok: bool


@pytest.fixture(autouse=True)
def _transport_guard():
    set_transport(UNREACHABLE)
    reset_circuit()
    yield
    set_transport(UNREACHABLE)
    reset_circuit()


async def test_timeout_raises_ai_timeout(db_conn):
    set_transport(FakeTransport(fail="timeout"))
    with pytest.raises(AppError) as exc:
        await call_llm(Purpose.QA, [{"role": "user", "content": "x"}])
    assert exc.value.code is ErrorCode.AI_TIMEOUT
    assert exc.value.http_status == 504


async def test_unavailable_raises_ai_unavailable(db_conn):
    set_transport(FakeTransport(fail="unavailable"))
    with pytest.raises(AppError) as exc:
        await call_llm(Purpose.QA, [{"role": "user", "content": "x"}])
    assert exc.value.code is ErrorCode.AI_UNAVAILABLE
    assert exc.value.http_status == 503


async def test_schema_invalid_twice_raises_ai_output_invalid(db_conn):
    # 两次都返回非法 JSON → 解析重试后仍坏 → AI_OUTPUT_INVALID，且只落审计不落业务数据
    set_transport(FakeTransport(json_text="完全不是 json"))
    with pytest.raises(AppError) as exc:
        await call_llm(Purpose.JUDGE, [{"role": "user", "content": "作答"}], schema=OkOut)
    assert exc.value.code is ErrorCode.AI_OUTPUT_INVALID
    assert exc.value.http_status == 502
    rows = await db.q(
        "SELECT purpose, error_code FROM ai_call_log WHERE user_id=:user_id", {}
    )
    assert any(r["error_code"] == "AI_OUTPUT_INVALID" for r in rows)


async def test_ai_call_log_eight_purposes_distinct_no_prompt(db_conn):
    set_transport(FakeTransport(text="ok", json_text='{"ok":true}'))
    for p in Purpose:
        schema = OkOut if p in {
            Purpose.JUDGE, Purpose.RETUNE, Purpose.MONITOR, Purpose.DIAGNOSE
        } else None
        await call_llm(p, [{"role": "user", "content": "c"}], schema=schema)

    rows = await db.q(
        "SELECT purpose, model, backend, error_code FROM ai_call_log WHERE user_id=:user_id", {}
    )
    assert len(rows) == 8, f"应落 8 行，实际 {len(rows)}"
    purposes = {r["purpose"] for r in rows}
    assert purposes == {p.value for p in Purpose}, "8 用途未被区分"

    # 无 prompt 全文字段：表不含 prompt 列，且任何文本列都不含 USER_DATA 包裹/系统声明
    cols = await db.admin_q("PRAGMA table_info(ai_call_log)")
    col_names = {row["name"] for row in cols}
    assert not any("prompt" in c for c in col_names), "ai_call_log 不应含 prompt 列"
    joined = " ".join(str(v) for r in rows for v in r.values())
    assert "<<<USER_DATA>>>" not in joined, "ai_call_log 不应存 prompt 全文"
    assert "安全约定" not in joined, "ai_call_log 不应存系统模板"


async def test_user_data_wrapped_in_messages(db_conn):
    fake = FakeTransport(text="ok")
    set_transport(fake)
    await call_llm(Purpose.QA, [{"role": "user", "content": "我的笔记：2+2=4"}])
    msgs = fake.last_messages
    assert msgs is not None
    system = next(m for m in msgs if m["role"] == "system")
    user = next(m for m in msgs if m["role"] == "user")
    assert "<<<USER_DATA>>>" in system["content"]  # 系统声明提及分隔符
    assert user["content"] == "<<<USER_DATA>>>\n我的笔记：2+2=4\n<<<END>>>"


async def test_circuit_breaker_fast_fail_after_failure(db_conn):
    set_transport(FakeTransport(fail="timeout"))
    with pytest.raises(AppError):
        await call_llm(Purpose.QA, [{"role": "user", "content": "x"}])
    # 熔断已开：即时可用 transport 也应快失败
    set_transport(FakeTransport(text="ok"))
    with pytest.raises(AppError) as exc:
        await call_llm(Purpose.QA, [{"role": "user", "content": "x"}])
    assert exc.value.code is ErrorCode.AI_UNAVAILABLE


async def test_judge_purpose_requires_schema(db_conn):
    set_transport(FakeTransport(text="ok"))
    with pytest.raises(ValueError):
        await call_llm(Purpose.JUDGE, [{"role": "user", "content": "x"}])  # 未传 schema


async def test_success_logs_ok_and_parses(db_conn):
    set_transport(FakeTransport(text="ok", json_text='{"ok":true}'))
    resp = await call_llm(Purpose.JUDGE, [{"role": "user", "content": "作答"}], schema=OkOut)
    assert isinstance(resp, LLMResponse)
    assert resp.parsed is not None and resp.parsed.ok is True
    rows = await db.q(
        "SELECT ok, error_code FROM ai_call_log WHERE user_id=:user_id", {}
    )
    assert rows and rows[0]["ok"] == 1 and rows[0]["error_code"] is None


async def test_stream_returns_llmstream(db_conn):
    fake = FakeTransport(chunks=["你", "好"])
    set_transport(fake)
    stream = await call_llm(Purpose.QA, [{"role": "user", "content": "x"}], stream=True)
    assert isinstance(stream, LLMStream)
    chunks = [c async for c in stream]
    assert chunks == ["你", "好"]
