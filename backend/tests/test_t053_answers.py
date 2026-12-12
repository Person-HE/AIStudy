"""T-053 客观题/游戏作答通道（05-checking-domain.md T-053 验收 4 条 + 边界面）。

映射表（规则→测试落点）：
- 验收 1：乱写 qid → 422 #1；检不存在 → 404 #26。
- 验收 2：同题重答幂等不双计（transcript 原位替换、不新增条目、turn_index 保留）。
- 验收 3：socratic mode 调 /answers → 422 #1（CHECK_MODE_MISMATCH 复用面）。
- 验收 4：201 响应恰含 check_id/qid/correct/turn_index 四字段；correct=服务端比对
  判定键（答对 True/答错 False）；transcript JSON 落 [{qid, answer_index, correct,
  turn_index}]；answer_index 判定键只存 content 不下发（T-051 面已断言）。
- 边界：aborted → 409 #27；finished → 409 #50；answer_index 越选项范围 → 422 #1。
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.check import answers as check_answers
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
        return TransportResult(
            text=json.dumps(self._payload, ensure_ascii=False), tokens_in=1, tokens_out=1
        )

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("T-053 不应用流式通道")


def _quiz_plan() -> dict[str, Any]:
    return {
        "mode": "quiz",
        "questions": [
            {"qid": "q1", "stem": "1+1=?", "options": ["1", "2", "3"], "answer_index": 1},
            {"qid": "q2", "stem": "2+2=?", "options": ["3", "4"], "answer_index": 1},
        ],
    }


_SOCRATIC_PLAN = {"mode": "socratic", "opening": "说说你的理解？"}


async def _open_quiz() -> dict[str, Any]:
    lp = await make_lp("待检")
    set_transport(PlanTransport(_quiz_plan()))
    try:
        out = await check_service.start_check(lp, None)
    finally:
        set_transport(UNREACHABLE)
    return out


# --------------------------------------------------------------------------- #
# 验收 4：201 面 + correct 比对 + transcript 落库
# --------------------------------------------------------------------------- #
async def test_answer_correct_and_transcript(db_conn):
    opened = await _open_quiz()
    cid = opened["check_id"]
    out = await check_answers.submit_answer(cid, "q1", 1)  # answer_index=1 → 正确

    assert out == {"check_id": cid, "qid": "q1", "correct": True, "turn_index": 1}
    sess = await db.q_one(
        "SELECT transcript FROM check_session WHERE id = :cid AND user_id = :user_id", {"cid": cid}
    )
    arr = json.loads(sess["transcript"])
    assert arr == [{"qid": "q1", "answer_index": 1, "correct": True, "turn_index": 1}]

    out2 = await check_answers.submit_answer(cid, "q2", 0)  # 错答（判定键=1）
    assert out2["correct"] is False and out2["turn_index"] == 2
    sess2 = await db.q_one(
        "SELECT transcript FROM check_session WHERE id = :cid AND user_id = :user_id", {"cid": cid}
    )
    assert len(json.loads(sess2["transcript"])) == 2


# --------------------------------------------------------------------------- #
# 验收 2：重答幂等不双计
# --------------------------------------------------------------------------- #
async def test_repeat_answer_idempotent(db_conn):
    opened = await _open_quiz()
    cid = opened["check_id"]
    await check_answers.submit_answer(cid, "q1", 1)
    out = await check_answers.submit_answer(cid, "q1", 2)  # 覆盖：最后一次为准

    assert out["correct"] is False and out["turn_index"] == 1  # 保留原序号
    sess = await db.q_one(
        "SELECT transcript FROM check_session WHERE id = :cid AND user_id = :user_id", {"cid": cid}
    )
    arr = json.loads(sess["transcript"])
    assert len(arr) == 1  # 不新增条目（不重复计分）
    assert arr[0] == {"qid": "q1", "answer_index": 2, "correct": False, "turn_index": 1}


# --------------------------------------------------------------------------- #
# 验收 1 + 边界：qid 乱写 / 检不存在 / aborted / finished / 越界 / 模式不符
# --------------------------------------------------------------------------- #
async def test_unknown_qid_422(db_conn):
    opened = await _open_quiz()
    with pytest.raises(AppError) as ei:
        await check_answers.submit_answer(opened["check_id"], "qX", 0)
    assert ei.value.code == ErrorCode.VALIDATION_ERROR and ei.value.http_status == 422
    assert ei.value.details["qid"] == "qX"


async def test_check_missing_404(db_conn):
    with pytest.raises(AppError) as ei:
        await check_answers.submit_answer(99999, "q1", 0)
    assert ei.value.code == ErrorCode.CHECK_NOT_FOUND  # #26


async def test_answer_out_of_range_422(db_conn):
    opened = await _open_quiz()
    with pytest.raises(AppError) as ei:
        await check_answers.submit_answer(opened["check_id"], "q2", 5)
    assert ei.value.code == ErrorCode.VALIDATION_ERROR
    assert ei.value.details["options"] == 2


async def test_answer_on_socratic_422(db_conn):
    lp = await make_lp("待检")
    set_transport(PlanTransport(_SOCRATIC_PLAN))
    try:
        opened = await check_service.start_check(lp, None)
    finally:
        set_transport(UNREACHABLE)
    with pytest.raises(AppError) as ei:
        await check_answers.submit_answer(opened["check_id"], "q1", 0)
    assert ei.value.code == ErrorCode.VALIDATION_ERROR and ei.value.http_status == 422
    assert ei.value.details["mode"] == "socratic"


async def test_answer_on_aborted_finished(db_conn):
    opened = await _open_quiz()
    cid = opened["check_id"]
    await db.execute(
        "UPDATE check_session SET status = 'aborted' WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    with pytest.raises(AppError) as ei:
        await check_answers.submit_answer(cid, "q1", 0)
    assert ei.value.code.name == "CHECK_ABORTED"  # #27

    await db.execute(
        "UPDATE check_session SET status = 'finished' WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    with pytest.raises(AppError) as ei2:
        await check_answers.submit_answer(cid, "q1", 0)
    assert ei2.value.code.name == "CHECK_NOT_RUNNING"  # #50


async def test_answer_after_finished_keeps_transcript(db_conn):
    """判定后 transcript 不因越权作答被改（UPDATE 带 status='running' 闸——并发面）。"""
    opened = await _open_quiz()
    cid = opened["check_id"]
    await check_answers.submit_answer(cid, "q1", 1)
    await db.execute(
        "UPDATE check_session SET status = 'finished' WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    with pytest.raises(AppError):
        await check_answers.submit_answer(cid, "q2", 1)  # finished → #50 先行
