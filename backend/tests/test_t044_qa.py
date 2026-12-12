"""T-044 答疑 SSE（04-learning-domain.md T-044 验收 3 条）。

映射表（规则→测试落点）：
- 验收 1：问当前小点内容→流式 token 帧 → done{conversation_id}；ai_conversation
  user+ai 两行同 session_id（ref_type=learning_point / ref_id=lp_id）；
  启发式命中不调 AI classify（transport.complete_calls==0）。
- 验收 2：问无关话题→ classify in_scope=false → SSE error 帧 OUT_OF_KB_SCOPE
  （契约 TOP 层 suggestions 排除当前库）＋不落任何 ai_conversation 行。
- 验收 3：preflight 复入→409 #48（服务层＋路由面）；流中 AI 失败→ error 帧
  AI_UNAVAILABLE、不落 assistant 行（user 行保留）。
- 口径：q 缺失/>2000→422（B17.9）；lp 不存在→404 #30（流建立前 JSON 面）；
  session_id=每问答对 uuid 组；conversation_id=assistant 行 id（内部定则）。
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import LLMUnavailable, reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core.error_codes import ErrorCode
from app.modules.points import qa as points_qa
from tests.conftest import NOW, UNREACHABLE, make_lp


async def _noop_worker(*args: Any, **kwargs: Any) -> None:  # noqa: RUF029
    return None


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t044.db")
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


class FakeTransport:
    """答疑双用途假 transport：complete=classify JSON；stream=token 块或失败。"""

    def __init__(
        self,
        *,
        complete_text: str = '{"in_scope": true}',
        chunks: list[str] | None = None,
        stream_fail: Exception | None = None,
    ) -> None:
        self._ct = complete_text
        self._chunks = chunks or []
        self._sf = stream_fail
        self.complete_calls = 0
        self.stream_calls = 0

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        self.complete_calls += 1
        return TransportResult(text=self._ct, tokens_in=1, tokens_out=1)

    async def stream(
        self, messages: list[dict[str, str]], *, first_byte_timeout: float
    ):
        self.stream_calls += 1
        if self._sf is not None:
            raise self._sf
        for c in self._chunks:
            yield c


def parse_sse(body: str) -> list[tuple[str, dict[str, Any] | None]]:
    events: list[tuple[str, dict[str, Any] | None]] = []
    for raw in body.split("\n\n"):
        if not raw.strip():
            continue
        evt, data = None, None
        for ln in raw.splitlines():
            if ln.startswith("event: "):
                evt = ln[len("event: "):].strip()
            elif ln.startswith("data: "):
                data = json.loads(ln[len("data: "):])
        events.append((evt, data))
    return events


async def _collect(gen) -> str:
    out: list[str] = []
    async for chunk in gen:
        out.append(chunk)
    return "".join(out)


def _seed_lp(title: str = "lp-t") -> int:
    """TestClient 独立 db（t044.db）：kb→kp(summary 命中素材)→lp 三层种子。"""
    conn = sqlite3.connect(main_mod.DB_PATH)
    try:
        conn.execute(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (1, 't044-库', ?)",
            (NOW,),
        )
        conn.execute(
            "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
            "VALUES (1, (SELECT id FROM knowledge_base WHERE user_id=1), 'kp-t', '一次函数知识点摘要', 1, ?)",
            (NOW,),
        )
        cur = conn.execute(
            "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
            "VALUES (1, (SELECT id FROM knowledge_point WHERE user_id=1), ?, 5, '未学', 1, ?)",
            (title, NOW),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def _seed_extra_kb(name: str) -> None:
    """【仅 client 路由面用】TestClient 独立 db 种子（sqlite3 admin 直插）。"""
    conn = sqlite3.connect(main_mod.DB_PATH)
    try:
        conn.execute(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (1, ?, ?)",
            (name, NOW),
        )
        conn.commit()
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# 验收 1：启发式命中 → 流式 token → done{conversation_id}
# --------------------------------------------------------------------------- #
async def test_inscope_heuristic_streams(db_conn):
    lp = await make_lp("未学")
    transport = FakeTransport(chunks=["先讲", "概念", "：", "缩小了", "范围。"])
    set_transport(transport)
    try:
        ctx = await points_qa.qa_preflight(lp)
        body = await _collect(points_qa.ask_gen(lp, "请讲 lp-t 这题的用法", ctx))
    finally:
        set_transport(UNREACHABLE)

    assert transport.complete_calls == 0  # 启发式命中，不调 classify
    events = parse_sse(body)
    assert [e for e, _ in events] == ["token"] * 5 + ["done"]
    _, done = events[-1]
    conv_id = done["conversation_id"]
    assert conv_id > 0
    rows = await db.q(
        "SELECT id, session_id, ref_type, ref_id, role, content FROM ai_conversation "
        "WHERE user_id = :user_id ORDER BY id",
        {},
    )
    assert [r["role"] for r in rows] == ["user", "ai"]
    assert rows[0]["ref_type"] == "learning_point" and rows[0]["ref_id"] == lp
    assert rows[0]["content"] == "请讲 lp-t 这题的用法"
    assert rows[1]["content"] == "先讲概念：缩小了范围。"  # token 拼接落库
    assert rows[0]["session_id"] == rows[1]["session_id"]  # 问答对同组
    assert rows[1]["id"] == conv_id  # conversation_id = assistant 行 id


# --------------------------------------------------------------------------- #
# 验收 2：无关话题 → OUT_OF_KB_SCOPE + suggestions（排除当前库）＋无落库
# --------------------------------------------------------------------------- #
async def test_out_of_scope_frame_no_rows(db_conn):
    lp = await make_lp("未学")
    await db.execute(
        "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, '邻域库-建议', :now)",
        {"now": NOW},
    )
    transport = FakeTransport(complete_text='{"in_scope": false}')
    set_transport(transport)
    try:
        ctx = await points_qa.qa_preflight(lp)
        body = await _collect(points_qa.ask_gen(lp, "梧桐夜雨奥古斯丁的真理观", ctx))
    finally:
        set_transport(UNREACHABLE)

    assert transport.complete_calls == 1  # 启发式 miss → classify 一次
    assert transport.stream_calls == 0
    events = parse_sse(body)
    assert [e for e, _ in events] == ["error"]
    _, frame = events[0]
    assert frame["code"] == "OUT_OF_KB_SCOPE"  # #24
    assert frame["message"] == "超出当前知识库范围，可建议切换/新建知识库"
    sugg = frame["suggestions"]
    assert sugg and all({"kb_id", "name"} <= set(s) for s in sugg)
    assert all(s["name"] != "kb-t" for s in sugg)  # 排除当前库
    assert any(s["name"] == "邻域库-建议" for s in sugg)
    rows = await db.q("SELECT id FROM ai_conversation WHERE user_id = :user_id", {})
    assert rows == []  # 不落任何行（user 也不落——该问题无会话）


# classify 命中 true → 正常流式（启发式 miss 分支叠加）
async def test_classify_true_streams(db_conn):
    lp = await make_lp("未学")
    await db.execute(
        "UPDATE knowledge_point SET summary = '一次函数概念', title = 'kp-t' WHERE user_id = :user_id",
        {},
    )
    transport = FakeTransport(
        complete_text='{"in_scope": true}', chunks=["域外", "问题", "但判定", "在范围内"]
    )
    set_transport(transport)
    try:
        ctx = await points_qa.qa_preflight(lp)
        body = await _collect(points_qa.ask_gen(lp, "完全无关的月亮话题", ctx))
    finally:
        set_transport(UNREACHABLE)

    assert transport.complete_calls == 1
    events = parse_sse(body)
    assert [e for e, _ in events] == ["token", "token", "token", "token", "done"]
    assert events[-1][1]["conversation_id"] > 0
    rows = await db.q("SELECT role FROM ai_conversation WHERE user_id = :user_id ORDER BY id", {})
    assert [r["role"] for r in rows] == ["user", "ai"]


# --------------------------------------------------------------------------- #
# 验收 3：并发 409 / 流中失败
# --------------------------------------------------------------------------- #
async def test_preflight_conflict_409(db_conn):
    lp = await make_lp("未学")
    await points_qa.qa_preflight(lp)  # 第一流占用
    from app.core.errors import AppError

    with pytest.raises(AppError) as ei:
        await points_qa.qa_preflight(lp)
    assert ei.value.code is ErrorCode.QA_CONCURRENT  # #48
    points_qa.qa_release(lp)


def test_router_qa_stream_and_409_face(client: TestClient):
    lp = _seed_lp()
    set_transport(FakeTransport(chunks=["回", "答", "完毕"]))
    try:
        r = client.get(f"/api/v1/points/{lp}/qa", params={"q": "讲讲 lp-t 这题"})
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        events = parse_sse(r.text)
        assert [e for e, _ in events] == ["token", "token", "token", "done"]  # 帧序
        assert events[-1][1]["conversation_id"] > 0
        # 人为持有锁模拟第一流在飞 → 第二条流 409 #48
        points_qa._QA_ACTIVE.add(lp)
        r2 = client.get(f"/api/v1/points/{lp}/qa", params={"q": "讲讲 lp-t 这题"})
        assert r2.status_code == 409
        assert r2.json()["code"] == "QA_CONCURRENT"
    finally:
        points_qa._QA_ACTIVE.clear()
        set_transport(UNREACHABLE)


async def test_stream_failure_error_frame(db_conn):
    lp = await make_lp("未学")
    await db.execute(
        "UPDATE knowledge_point SET summary = '一次函数知识点摘要', title = 'kp-t' WHERE user_id = :user_id",
        {},
    )
    transport = FakeTransport(
        complete_text='{"in_scope": true}', stream_fail=LLMUnavailable("网络 断")
    )
    set_transport(transport)
    try:
        ctx = await points_qa.qa_preflight(lp)
        body = await _collect(points_qa.ask_gen(lp, "问一下 kp-t 摘要啥意思", ctx))
    finally:
        set_transport(UNREACHABLE)

    events = parse_sse(body)
    assert [e for e, _ in events] == ["error"]
    _, frame = events[0]
    assert frame["code"] == "AI_UNAVAILABLE"  # #21（transport 层分流）
    rows = await db.q("SELECT role FROM ai_conversation WHERE user_id = :user_id ORDER BY id", {})
    assert [r["role"] for r in rows] == ["user"]  # user 保留、assistant 不落
    points_qa.qa_release(lp)  # 失败后锁释放可复用


# --------------------------------------------------------------------------- #
# 参数与路由面（B17.9 q≤2000 / lp 不存在 404 流建立前）
# --------------------------------------------------------------------------- #
def test_router_validation_faces(client: TestClient):
    r = client.get("/api/v1/points/1/qa")  # 缺 q
    assert r.status_code == 422
    r2 = client.get("/api/v1/points/1/qa", params={"q": "长" * 2001})
    assert r2.status_code == 422  # q ≤2000（B17.9）
    r3 = client.get("/api/v1/points/999999/qa", params={"q": "无关话题"})
    assert r3.status_code == 404  # lp 不存在：preflight 在流建立前 JSON 收口
    assert r3.json()["code"] == "LP_NOT_FOUND"  # #30
