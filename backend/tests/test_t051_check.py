"""T-051 开检与模式选用（05-checking-domain.md T-051 验收 6 条）。

映射表（规则→测试落点）：
- 验收 1：待检 lp 开检→201（router 面）；session status=running、judge_signals 为空；
  content 四模式结构、判定键 answer_index 只落库不下发。
- 验收 2：学习中 lp→422 #1（VALIDATION_ERROR；CHECK_STATUS_INVALID 复用语义）；
  lp 不存在→404 #30。
- 验收 3：双开→409 #25 details.check_id 供续；不带 mode/mode 相同的重复开检同面。
- 验收 4：running 带新 mode→同 check_id 200 幂等更新（transcript 保留不回滚），
  mode_source="user"。
- 验收 5：mode 省略→AI 决策点⑤ mode_source="ai"（概念→socratic/feynman、
  技能→quiz、game 需 game_type——plan 校验面）；用户覆盖不改判（改判→#23）。
- 验收 6：finished 会话不阻塞新建（规则 6，模式不可回改=历史不可变）。
"""
from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.check import service as check_service
from tests.conftest import NOW, UNREACHABLE, make_lp


async def _noop_worker(*args: Any, **kwargs: Any) -> None:  # noqa: RUF029
    return None


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t051.db")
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


class PlanTransport:
    """决策点⑤假 transport：complete 固定返回 ModePlan JSON。"""

    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload
        self.complete_calls = 0

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        self.complete_calls += 1
        return TransportResult(
            text=json.dumps(self._payload, ensure_ascii=False), tokens_in=1, tokens_out=1
        )

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("T-051 开检不应用流式通道")


def _quiz_plan() -> dict[str, Any]:
    return {
        "mode": "quiz",
        "questions": [
            {"qid": "q1", "stem": "1+1=?", "options": ["1", "2"], "answer_index": 1},
            {"qid": "q2", "stem": "2+2=?", "options": ["3", "4"], "answer_index": 1},
        ],
    }


def _socratic_plan() -> dict[str, Any]:
    return {"mode": "socratic", "opening": "你能说说一次函数图像为什么是直线吗？"}


async def _session_row(lp_id: int) -> dict[str, Any]:
    rows = await db.q(
        "SELECT * FROM check_session WHERE lp_id = :lp AND user_id = :user_id "
        "AND deleted_at IS NULL ORDER BY id DESC",
        {"lp": lp_id},
    )
    assert rows, "check_session 未落库"
    return dict(rows[-1])


# --------------------------------------------------------------------------- #
# 验收 1：待检开检 → running + content 四模式 + 判定键不下发
# --------------------------------------------------------------------------- #
async def test_pending_user_mode_creates_running(db_conn):
    lp = await make_lp("待检")
    transport = PlanTransport(_quiz_plan())
    set_transport(transport)
    try:
        out = await check_service.start_check(lp, "quiz")
    finally:
        set_transport(UNREACHABLE)

    assert out["created"] is True and out["check_id"] > 0
    assert out["mode"] == "quiz" and out["mode_source"] == "user"
    qs = out["content"]["questions"]
    assert all("answer_index" not in q for q in qs)  # 判定键不下发（契约 §6 注）
    assert [q["qid"] for q in qs] == ["q1", "q2"]  # 服务端重排防碰撞
    assert transport.complete_calls == 1  # 覆盖模式也走决策点⑤出内容

    row = await _session_row(lp)
    assert row["status"] == "running"  # 无 in_progress（B3.1）
    assert row["mode"] == "quiz" and row["mode_source"] == "user"
    assert row["judge_signals"] is None
    stored = json.loads(row["content"])
    assert stored["questions"][0]["answer_index"] == 1  # 判定键落服务端
    assert row["started_at"] is not None


async def test_auto_mode_ai_source_opening(db_conn):
    lp = await make_lp("待检")
    transport = PlanTransport(_socratic_plan())
    set_transport(transport)
    try:
        out = await check_service.start_check(lp, None)
    finally:
        set_transport(UNREACHABLE)

    assert out["mode"] == "socratic" and out["mode_source"] == "ai"
    assert out["content"] == {"mode": "socratic", "opening": "你能说说一次函数图像为什么是直线吗？"}
    row = await _session_row(lp)
    assert row["mode_source"] == "ai"


# --------------------------------------------------------------------------- #
# 验收 2：非待检 422 #1 / lp 不存在 404 #30
# --------------------------------------------------------------------------- #
async def test_not_pending_422_validation(db_conn):
    lp = await make_lp("学习中")
    with pytest.raises(AppError) as ei:
        await check_service.start_check(lp, None)
    err = ei.value
    assert err.code == ErrorCode.VALIDATION_ERROR and err.http_status == 422
    assert err.details["from"] == "学习中" and err.details["lp_id"] == lp


async def test_lp_missing_404(db_conn):
    with pytest.raises(AppError) as ei:
        await check_service.start_check(9999, None)
    assert ei.value.code == ErrorCode.LP_NOT_FOUND


async def test_invalid_mode_422(db_conn):
    lp = await make_lp("待检")
    with pytest.raises(AppError) as ei:
        await check_service.start_check(lp, "trivia")
    err = ei.value
    assert err.code == ErrorCode.VALIDATION_ERROR and err.http_status == 422
    assert err.details["field"] == "mode"


# --------------------------------------------------------------------------- #
# 验收 3：双开 409 #25（check_id 供续）；同 mode/不带 mode 重复开检同面
# --------------------------------------------------------------------------- #
async def _open_first(lp_id: int, mode: str | None, payload: dict[str, Any]) -> dict[str, Any]:
    set_transport(PlanTransport(payload))
    try:
        return await check_service.start_check(lp_id, mode)
    finally:
        set_transport(UNREACHABLE)


async def test_duplicate_open_409_with_check_id(db_conn):
    lp = await make_lp("待检")
    first = await _open_first(lp, None, _socratic_plan())
    with pytest.raises(AppError) as ei:
        await check_service.start_check(lp, None)  # 不带 mode 重复开检
    err = ei.value
    assert err.code.name == "CHECK_ALREADY_RUNNING" and err.http_status == 409
    assert err.details["check_id"] == first["check_id"]

    with pytest.raises(AppError) as ei2:
        await check_service.start_check(lp, "socratic")  # 同 mode 重复开检
    assert ei2.value.code.name == "CHECK_ALREADY_RUNNING"
    assert ei2.value.details["check_id"] == first["check_id"]


# --------------------------------------------------------------------------- #
# 验收 4：running 带新 mode → 同 check_id 幂等更新，transcript 保留
# --------------------------------------------------------------------------- #
async def test_switch_mode_same_id_200_keeps_transcript(db_conn):
    lp = await make_lp("待检")
    first = await _open_first(lp, None, _quiz_plan())
    await db.execute(
        "UPDATE check_session SET transcript = :t WHERE id = :cid AND user_id = :user_id",
        {"t": json.dumps([{"role": "user", "content": "已答 q1"}], ensure_ascii=False),
         "cid": first["check_id"]},
    )

    transport = PlanTransport(_socratic_plan())
    set_transport(transport)
    try:
        out = await check_service.start_check(lp, "socratic")
    finally:
        set_transport(UNREACHABLE)

    assert out["created"] is False  # 200 幂等更新面（router 按此回 200）
    assert out["check_id"] == first["check_id"]
    assert out["mode"] == "socratic" and out["mode_source"] == "user"
    assert out["content"]["opening"].startswith("你能说说")

    row = await _session_row(lp)
    assert row["id"] == first["check_id"] and row["mode"] == "socratic"
    assert json.loads(row["transcript"])[0]["content"] == "已答 q1"  # 不回滚
    assert json.loads(row["content"])["opening"]  # content 已切新模式


async def test_switch_mode_concurrent_window_falls_back_409(db_conn, monkeypatch):
    """UPDATE 落空（读后恰被改状态）→ 互斥面 409（tx 回滚，不产生半更新）。"""
    lp = await make_lp("待检")
    first = await _open_first(lp, None, _quiz_plan())
    await db.execute(
        "UPDATE check_session SET status = 'aborted' WHERE id = :cid AND user_id = :user_id",
        {"cid": first["check_id"]},
    )
    stale = {"id": first["check_id"], "mode": "quiz", "mode_source": "ai", "content": "{}"}

    async def _stale_running(rid: int):
        return stale

    monkeypatch.setattr(check_service, "_running_session", _stale_running)
    transport = PlanTransport(_socratic_plan())
    set_transport(transport)
    try:
        with pytest.raises(AppError) as ei:
            await check_service.start_check(lp, "socratic")
    finally:
        set_transport(UNREACHABLE)
    assert ei.value.code.name == "CHECK_ALREADY_RUNNING"
    row = await _session_row(lp)
    assert row["mode"] == "quiz" and row["status"] == "aborted"  # tx 回滚未改


# --------------------------------------------------------------------------- #
# 验收 5 补面：决策点⑤输出语义缺口 → #23（不 fabricated）
# --------------------------------------------------------------------------- #
async def test_plan_game_missing_game_type_23(db_conn):
    lp = await make_lp("待检")
    set_transport(PlanTransport({"mode": "game"}))
    try:
        with pytest.raises(AppError) as ei:
            await check_service.start_check(lp, None)
    finally:
        set_transport(UNREACHABLE)
    assert ei.value.code.name == "AI_OUTPUT_INVALID"
    assert await db.q(
        "SELECT id FROM check_session WHERE user_id = :user_id", {}
    ) == []  # 失败不落会话


async def test_plan_override_mismatch_23(db_conn):
    lp = await make_lp("待检")
    set_transport(PlanTransport(_quiz_plan()))  # AI 违背覆盖语义（socratic→quiz）
    try:
        with pytest.raises(AppError) as ei:
            await check_service.start_check(lp, "socratic")
    finally:
        set_transport(UNREACHABLE)
    assert ei.value.code.name == "AI_OUTPUT_INVALID"
    assert ei.value.details == {"mode": "quiz", "expect": "socratic"}


async def test_plan_opening_blank_23(db_conn):
    lp = await make_lp("待检")
    set_transport(PlanTransport({"mode": "feynman", "opening": "  "}))
    try:
        with pytest.raises(AppError) as ei:
            await check_service.start_check(lp, None)
    finally:
        set_transport(UNREACHABLE)
    assert ei.value.details == {"need": "opening"}


# --------------------------------------------------------------------------- #
# 验收 6：finished 会话不阻塞新建（规则 6：模式不可回改=新建新会话）
# --------------------------------------------------------------------------- #
async def test_finished_session_not_blocking(db_conn):
    """规则 6：aborted 会话不占互斥、可重开新检（T-055 rule 2 同一互斥口径）。"""
    lp = await make_lp("待检")
    first = await _open_first(lp, None, _socratic_plan())
    # 模拟 T-055 abort 的同事务面：session→aborted、lp 检中→待检（回流边 ⑤）
    await db.execute(
        "UPDATE check_session SET status = 'aborted' WHERE id = :cid AND user_id = :user_id",
        {"cid": first["check_id"]},
    )
    await db.execute(
        "UPDATE learning_point SET status = '待检' WHERE id = :lp AND user_id = :user_id",
        {"lp": lp},
    )
    again = await _open_first(lp, None, _socratic_plan())
    assert again["created"] is True and again["check_id"] != first["check_id"]


async def test_finished_check_reopen_requires_pending(db_conn):
    """complete 收口的 finished 检：lp 已迁移（已掌握/未学），重开按状态面拒绝（非 #25）。"""
    lp = await make_lp("待检")
    first = await _open_first(lp, None, _socratic_plan())
    # 模拟 T-054 finished 收口：lp 仍处于迁移后状态（此处以检中迁移面逼近：lp=已掌握）
    await db.execute(
        "UPDATE check_session SET status = 'finished' WHERE id = :cid AND user_id = :user_id",
        {"cid": first["check_id"]},
    )
    await db.execute(
        "UPDATE learning_point SET status = '已掌握' WHERE id = :lp AND user_id = :user_id",
        {"lp": lp},
    )
    with pytest.raises(AppError) as ei:
        await check_service.start_check(lp, None)
    assert ei.value.code == ErrorCode.VALIDATION_ERROR
    assert ei.value.details["from"] == "已掌握"


# --------------------------------------------------------------------------- #
# router 面：201 新建 / 200 切换 / 409 #25 body
# --------------------------------------------------------------------------- #
def _router_seed() -> int:
    import sqlite3

    conn = sqlite3.connect(main_mod.DB_PATH)
    try:
        conn.execute(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (1, 't051-库', ?)",
            (NOW,),
        )
        conn.execute(
            "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
            "VALUES (1, (SELECT id FROM knowledge_base WHERE user_id=1), 'kp-t', '摘要', 1, ?)",
            (NOW,),
        )
        cur = conn.execute(
            "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
            "VALUES (1, (SELECT id FROM knowledge_point WHERE user_id=1), 'lp-t', 5, '待检', 1, ?)",
            (NOW,),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def test_router_201_then_200_switch_then_409(client: TestClient):
    lp = _router_seed()
    set_transport(PlanTransport(_quiz_plan()))
    try:
        r1 = client.post(f"/api/v1/points/{lp}/checks", json={"mode": "quiz"})
        assert r1.status_code == 201
        b1 = r1.json()
        check_id = b1["check_id"]
        assert b1["mode"] == "quiz" and b1["mode_source"] == "user"
        assert "answer_index" not in json.dumps(b1["content"])

        set_transport(PlanTransport(_socratic_plan()))
        r2 = client.post(f"/api/v1/points/{lp}/checks", json={"mode": "socratic"})
        assert r2.status_code == 200  # 幂等更新面
        assert r2.json()["check_id"] == check_id
        assert r2.json()["mode"] == "socratic"

        set_transport(PlanTransport(_socratic_plan()))
        r3 = client.post(f"/api/v1/points/{lp}/checks", json=None)
        assert r3.status_code == 409
        assert r3.json()["code"] == "CHECK_ALREADY_RUNNING"
        assert r3.json()["details"]["check_id"] == check_id
    finally:
        set_transport(UNREACHABLE)


def test_router_learning_422_body(client: TestClient):
    lp = _router_seed()
    import sqlite3

    conn = sqlite3.connect(main_mod.DB_PATH)
    try:
        conn.execute("UPDATE learning_point SET status = '学习中' WHERE id = ?", (lp,))
        conn.commit()
    finally:
        conn.close()
    set_transport(PlanTransport(_socratic_plan()))
    try:
        r = client.post(f"/api/v1/points/{lp}/checks", json={})
    finally:
        set_transport(UNREACHABLE)
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"]["from"] == "学习中"
