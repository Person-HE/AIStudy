"""T-047 学域异常与创面断言（04-learning-domain.md T-047 映射表的 QA 面）。

映射表（错误码逐码断言——每码 ≥1 行为断言）：
- #24 OUT_OF_KB_SCOPE：越界问答→ SSE error 帧顶层 suggestions + 任何行不落（AC-008-2）。
- #48 QA_CONCURRENT：preflight 复入 409（路由面同码）。
- #21 AI_UNAVAILABLE：流中传输层不可达 → SSE error 帧（AC-008-1 内异常收口）。
- #22 AI_TIMEOUT：流中超时 → SSE error 帧（第 2 轮 B7 回填码）。
- AC-008-1 范围内：流式 token→done 正常（T-044 详细面，此处补一最小可诊面）。
"""
from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import LLMTimeout, LLMUnavailable, reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core.error_codes import ErrorCode
from app.modules.points import qa as points_qa
from tests.conftest import UNREACHABLE, make_lp
from tests.test_t044_qa import FakeTransport, parse_sse


async def _noop_worker(*args: Any, **kwargs: Any) -> None:  # noqa: RUF029
    return None


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t047qa.db")
    monkeypatch.setattr(main_mod, "run_worker", _noop_worker)
    monkeypatch.setattr("app.config.settings.data_dir", tmp_path / "files")
    with TestClient(main_mod.app) as c:
        yield c


@pytest.fixture(autouse=True)
def _transport_guard():
    set_transport(UNREACHABLE)
    reset_circuit()
    yield
    set_transport(UNREACHABLE)
    reset_circuit()
    points_qa._QA_ACTIVE.clear()


async def _collect(gen) -> str:
    out: list[str] = []
    async for chunk in gen:
        out.append(chunk)
    return "".join(out)


# --------------------------------------------------------------------------- #
# AC-008-2（#24）：越界不误导——码表文案 + 建议库 + 无落库
# --------------------------------------------------------------------------- #
async def test_out_of_scope_keeps_history_honest(db_conn):
    lp = await make_lp("学习中")
    transport = FakeTransport(complete_text='{"in_scope": false}')
    set_transport(transport)
    try:
        ctx = await points_qa.qa_preflight(lp)
        body = await _collect(points_qa.ask_gen(lp, "罗马逗帝王逸事", ctx))
    finally:
        set_transport(UNREACHABLE)
    events = parse_sse(body)
    frame = events[0][1]
    assert frame["code"] == "OUT_OF_KB_SCOPE"  # #24
    assert frame["message"] == "超出当前知识库范围，可建议切换/新建知识库"  # 码表原文（不误导）
    rows = await db.q("SELECT id FROM ai_conversation WHERE user_id = :user_id", {})
    assert rows == []  # 越界正文不落（无会话会话）


# --------------------------------------------------------------------------- #
# AC-008-1（#48 并发；#21/#21 流创面）
# --------------------------------------------------------------------------- #
async def test_qa_concurrent_preflight_409(db_conn):
    lp = await make_lp("学习中")
    await points_qa.qa_preflight(lp)
    from app.core.errors import AppError

    with pytest.raises(AppError) as ei:
        await points_qa.qa_preflight(lp)
    assert ei.value.code is ErrorCode.QA_CONCURRENT  # #48
    points_qa.qa_release(lp)


async def test_stream_unavailable_maps_21(db_conn):
    lp = await make_lp("学习中")
    await db.execute(
        "UPDATE knowledge_point SET title='kp-t', summary='要点摘要课' WHERE user_id = :user_id",
        {},
    )
    transport = FakeTransport(
        complete_text='{"in_scope": true}', stream_fail=LLMUnavailable("断网")
    )
    set_transport(transport)
    try:
        ctx = await points_qa.qa_preflight(lp)
        body = await _collect(points_qa.ask_gen(lp, "问 kp-t 的要点摘要", ctx))
    finally:
        set_transport(UNREACHABLE)
    frame = parse_sse(body)[0][1]
    assert frame["code"] == "AI_UNAVAILABLE"  # #21
    assert frame["message"] == "AI 暂不可用，本地已学内容仍可查看"


async def test_stream_timeout_maps_22(db_conn):
    """#22（B7 回填）：SSE 首字超时 → AI_TIMEOUT 帧（非 #21 同路）。"""
    lp = await make_lp("学习中")
    await db.execute(
        "UPDATE knowledge_point SET title='kp-t', summary='要点摘要课' WHERE user_id = :user_id",
        {},
    )
    transport = FakeTransport(
        complete_text='{"in_scope": true}', stream_fail=LLMTimeout("首字超时")
    )
    set_transport(transport)
    try:
        ctx = await points_qa.qa_preflight(lp)
        body = await _collect(points_qa.ask_gen(lp, "问 kp-t 的要点摘要", ctx))
    finally:
        set_transport(UNREACHABLE)
    frame = parse_sse(body)[0][1]
    assert frame["code"] == "AI_TIMEOUT"  # #22（504）
    assert frame["message"] == "AI 响应超时，请重试"
    rows = await db.q(
        "SELECT role FROM ai_conversation WHERE user_id = :user_id ORDER BY id", {}
    )
    assert [r["role"] for r in rows] == ["user"]  # user 行保留：transcript 追责 + 重问上下文


# --------------------------------------------------------------------------- #
# AC-008-1 最小可诊面：范围内问答 token→done（T-044 详细面之外的分诊回归）
# --------------------------------------------------------------------------- #
async def test_inscope_minimal_flow(db_conn):
    lp = await make_lp("学习中")
    transport = FakeTransport(chunks=["答", "案"])
    set_transport(transport)
    try:
        ctx = await points_qa.qa_preflight(lp)
        body = await _collect(points_qa.ask_gen(lp, "讲讲 lp-t", ctx))
    finally:
        set_transport(UNREACHABLE)
    events = parse_sse(body)
    assert [e for e, _ in events] == ["token", "token", "done"]
    assert events[-1][1]["conversation_id"] > 0


async def test_qa_stream_200_face(client: TestClient):
    """路由面（422/404 已在 T-044 test_router_validation_faces；这里核 200 SSE 头）。"""
    import sqlite3

    sqlite_conn = sqlite3.connect(main_mod.DB_PATH)
    try:
        sqlite_conn.execute(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (1, 't047qa-库', '2026-10-19T00:00:00Z')"
        )
        sqlite_conn.execute(
            "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
            "VALUES (1, (SELECT id FROM knowledge_base WHERE user_id=1), 'kp-t', '摘要素材', 1, '2026-10-19T00:00:00Z')"
        )
        cur = sqlite_conn.execute(
            "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
            "VALUES (1, (SELECT id FROM knowledge_point WHERE user_id=1), 'lp-t', 5, '学习中', 1, '2026-10-19T00:00:00Z')"
        )
        sqlite_conn.commit()
        lp = int(cur.lastrowid)
    finally:
        sqlite_conn.close()
    set_transport(FakeTransport(chunks=["好"]))
    try:
        r = client.get(f"/api/v1/points/{lp}/qa", params={"q": "讲讲 lp-t"})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        events = parse_sse(r.text)
        assert events[-1][0] == "done"
    finally:
        set_transport(UNREACHABLE)
        points_qa._QA_ACTIVE.clear()
