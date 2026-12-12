"""T-055 中止与恢复（05-checking-domain.md T-055 验收 3 条 + 错误面）。

映射表（规则→测试落点）：
- 验收 1：abort → session status=aborted + finished_at 语义时间戳；同事务 lp 检中→
  待检（边 ⑤；返回前断言二者已同时生效）；不判定不落 result/judge_signals。
- 验收 2：已 finished 再 abort → 409 #50；aborted 再 abort → 409 #50；重开无互斥
  冲突（aborted 不占互斥，新检新 id）。
- 验收 3：无 cleanup_aborted_stale 任务注册（JobType 枚举 + worker.TASKS 双面枚举，
  ops §3 一致——B19 反自造任务）。
- 边界：检不存在 → 404 #26；GET 查询面 aborted 含 finished_at 无 result（T-054 面）。
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from app.ai_core.llm import reset_circuit, set_transport
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs import worker as jobs_worker
from app.jobs.types import JobType
from app.modules.check import abort as check_abort
from app.modules.check import service as check_service
from tests.conftest import UNREACHABLE, make_lp


@pytest.fixture(autouse=True)
def _guard():
    set_transport(UNREACHABLE)
    reset_circuit()
    yield
    set_transport(UNREACHABLE)
    reset_circuit()


class PlanTransport:
    """决策点⑤假 transport：complete 固定返回 ModePlan JSON。"""

    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> "TransportResult":
        from app.ai_core.schemas import TransportResult as TR

        return TR(text=json.dumps(self._payload, ensure_ascii=False), tokens_in=1, tokens_out=1)

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("T-055 不应用流式通道")


_SOCRATIC_PLAN = {"mode": "socratic", "opening": "说说你的理解？"}


async def _open() -> dict[str, Any]:
    lp = await make_lp("待检")
    set_transport(PlanTransport(_SOCRATIC_PLAN))
    try:
        out = await check_service.start_check(lp, None)
    finally:
        set_transport(UNREACHABLE)
    return {"check_id": out["check_id"], "lp_id": lp}


# --------------------------------------------------------------------------- #
# 验收 1：中止同事务收口
# --------------------------------------------------------------------------- #
async def test_abort_flips_session_and_lp(db_conn):
    opened = await _open()
    cid = opened["check_id"]

    out = await check_abort.abort_check(cid)

    assert out == {"check_id": cid, "status": "aborted"}
    sess = await db.q_one(
        "SELECT status, result, judge_signals, finished_at, transcript "
        "FROM check_session WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    assert sess["status"] == "aborted" and sess["finished_at"] is not None
    assert sess["result"] is None and sess["judge_signals"] is None  # 不判定不落信号
    assert sess["transcript"] is None  # 会话保留原样供审计（不清理）
    lp = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": opened["lp_id"]},
    )
    assert lp["status"] == "待检"  # 同事务边 ⑤（AC-010-2）


async def test_reopen_after_abort_no_mutex_conflict(db_conn):
    """aborted 不占互斥 → 同 lp 重开新检（T-051 rule 2 同口径）。"""
    opened = await _open()
    await check_abort.abort_check(opened["check_id"])
    set_transport(PlanTransport(_SOCRATIC_PLAN))
    try:
        out = await check_service.start_check(opened["lp_id"], None)
    finally:
        set_transport(UNREACHABLE)
    assert out["created"] is True and out["check_id"] != opened["check_id"]


# --------------------------------------------------------------------------- #
# 验收 2：重复中止 / finished 中止 / 404
# --------------------------------------------------------------------------- #
async def test_abort_on_finished_aborted_missing(db_conn):
    opened = await _open()
    cid = opened["check_id"]

    with pytest.raises(AppError) as ei:
        await check_abort.abort_check(cid + 999)
    assert ei.value.code.name == "CHECK_NOT_FOUND" and ei.value.http_status == 404  # #26

    first = await check_abort.abort_check(cid)  # 第一次成功
    assert first["status"] == "aborted"
    with pytest.raises(AppError) as ei2:
        await check_abort.abort_check(cid)  # aborted 再 abort → #50
    assert ei2.value.code.name == "CHECK_NOT_RUNNING"  # #50

    await db.execute(
        "UPDATE check_session SET status = 'finished' WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    with pytest.raises(AppError) as ei3:
        await check_abort.abort_check(cid)  # finished 再 abort → #50
    assert ei3.value.http_status == 409


async def test_abort_results_preserve_on_finished(db_conn):
    """finished 后 abort 被拒且判定记录原样保留（审计面）。"""
    opened = await _open()
    cid = opened["check_id"]
    await db.execute(
        "UPDATE check_session SET status = 'finished', result = 'mastered', "
        "judge_signals = '{\"consistency\": 0.9}' , judge_summary = '掌握' "
        "WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    with pytest.raises(AppError):
        await check_abort.abort_check(cid)
    sess = await db.q_one(
        "SELECT status, result, judge_summary FROM check_session "
        "WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    assert sess["status"] == "finished" and sess["result"] == "mastered"
    assert sess["judge_summary"] == "掌握"  # 未被中止破坏


# --------------------------------------------------------------------------- #
# 验收 3：无自造扫尾任务（B19）
# --------------------------------------------------------------------------- #
def test_no_cleanup_aborted_stale_registered():
    assert "cleanup_aborted_stale" not in [t.value for t in JobType]  # 枚举面
    assert "cleanup_aborted_stale" not in jobs_worker.TASKS  # 任务体注册面


# --------------------------------------------------------------------------- #
# router 面 + GET aborted 查询
# --------------------------------------------------------------------------- #
async def test_get_check_aborted_face(db_conn):
    opened = await _open()
    cid = opened["check_id"]
    await check_abort.abort_check(cid)
    from app.modules.check import complete as check_complete

    got = await check_complete.get_check(cid)
    assert got["status"] == "aborted"
    assert "result" not in got and "judge_signals" not in got  # 不判定面
    assert got["finished_at"] is not None  # aborted 语义时间戳（T-054 GET 面）
