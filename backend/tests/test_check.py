"""T-058 检域集成聚合（AC-009/010 + 错误码逐码 + R2/事务回滚联测）。

映射表（规则→测试落点；test_t051~t055 为逐任务层，本文件为域级聚合验收）：
- 错误码逐码 >=1（rule 4）——落点索引：
  #25 CHECK_ALREADY_RUNNING → test_ac010_mutex_and_abort_revert（+ t051 验收 3）
  #26 CHECK_NOT_FOUND       → test_finished_and_abort_faces + t052/t053/t054 边界
  #27 CHECK_ABORTED         → test_ac010 / test_finished_and_abort_faces + t054 aborted 面
  #28 JUDGE_SIGNAL_MISSING  → test_judge.py R2 面 + t054 缺信号面
  #29 INVALID_STATE_TRANSITION → test_state_edge_29_invalid_transition
  #1  VALIDATION_ERROR      → test_answers_out_of_set_qid_422 + t051 模式面
  #49 CHECK_TURN_BUSY       → test_t052_turns.test_double_turn_busy_409（唯一入口）
  #50 CHECK_NOT_RUNNING     → test_finished_and_abort_faces + t052/t053 边界
  #23 AI_OUTPUT_INVALID     → test_judge.py schema 面 + t051 plan 缺口面
  #21 AI_UNAVAILABLE        → test_complete_without_transport_ai_unavailable + t052 帧
- AC-009-1/2（rule 1）：test_ac009_mastered_pass / test_ac009_not_mastered_revert
- AC-010-1/2（rule 2）：test_ac010_mutex_and_abort_revert
- R2（rule 3）：判出面归 test_judge.py；本文件 hook 抛错回滚联测（验收 2）
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core import hooks as check_hooks
from app.core import status_machine
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.check import abort as check_abort
from app.modules.check import answers as check_answers
from app.modules.check import complete as check_complete
from app.modules.check import service as check_service
from app.modules.check import turns as check_turns
from tests.conftest import UNREACHABLE, make_lp


class JudgeTransport:
    """决策点⑥假 transport：complete 按调用序列返回 JSON 文本。"""

    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self._payloads = payloads

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        return TransportResult(
            text=json.dumps(self._payloads[min(len(self._payloads) - 1, 0)], ensure_ascii=False),
            tokens_in=1,
            tokens_out=1,
        )

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("T-058 判定不应用流式通道")


class PlanTransport:
    """决策点⑤假 transport：complete 固定返回 ModePlan JSON。"""

    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        return TransportResult(
            text=json.dumps(self._payload, ensure_ascii=False), tokens_in=1, tokens_out=1
        )

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("开检不应用流式通道")


_SOCRATIC_PLAN = {"mode": "socratic", "opening": "说说你理解的定义？"}
_QUIZ_PLAN = {
    "mode": "quiz",
    "questions": [
        {"qid": "q1", "stem": "1+1=?", "options": ["1", "2"], "answer_index": 1},
        {"qid": "q2", "stem": "2+2=?", "options": ["3", "4"], "answer_index": 1},
    ],
}
_JUDGE_MASTERED = {
    "result": "mastered",
    "judge_signals": {"consistency": 0.9, "recall_completeness": 0.8, "turns": 2},
    "judge_summary": "聚合判定掌握",
}


@pytest.fixture(autouse=True)
def _guards():
    set_transport(UNREACHABLE)
    reset_circuit()
    saved = list(check_hooks._CHECK_MASTERED_HOOKS)
    check_hooks._CHECK_MASTERED_HOOKS.clear()
    yield
    check_hooks._CHECK_MASTERED_HOOKS.clear()
    check_hooks._CHECK_MASTERED_HOOKS.extend(saved)
    set_transport(UNREACHABLE)
    reset_circuit()
    check_turns._TURN_ACTIVE.clear()


async def _open_on(lp_id: int, plan: dict[str, Any], mode: str | None = None) -> int:
    set_transport(PlanTransport(plan))
    try:
        out = await check_service.start_check(lp_id, mode)
    finally:
        set_transport(UNREACHABLE)
    return int(out["check_id"])


async def test_error_code_registry_complete():
    """rule 4 错误码列全：十码在 ErrorCode 注册表（行为面按映射表索引逐处断言）。"""
    for name in (
        "CHECK_ALREADY_RUNNING",
        "CHECK_NOT_FOUND",
        "CHECK_ABORTED",
        "JUDGE_SIGNAL_MISSING",
        "INVALID_STATE_TRANSITION",
        "VALIDATION_ERROR",
        "CHECK_TURN_BUSY",
        "CHECK_NOT_RUNNING",
        "AI_OUTPUT_INVALID",
        "AI_UNAVAILABLE",
    ):
        assert getattr(ErrorCode, name).name == name


# --------------------------------------------------------------------------- #
# AC-009-1：正常判过 → 已掌握；AC-009-2：未过 → 未学回流
# --------------------------------------------------------------------------- #
async def test_ac009_mastered_pass(db_conn):
    """AC-009-1：判定 mastered → lp 已掌握 + 钩子恰一次（订阅位全跑）。"""
    lp_id = await make_lp("待检")
    cid = await _open_on(lp_id, _SOCRATIC_PLAN)
    hits: list[str] = []

    @check_hooks.register_check_mastered
    async def _rec(lp: dict[str, Any]) -> None:
        hits.append(str(lp["lp_id"]))

    set_transport(JudgeTransport([_JUDGE_MASTERED]))
    try:
        out = await check_complete.complete_check(cid, "对应关系是本质")
    finally:
        set_transport(UNREACHABLE)

    assert out["result"] == "mastered" and out["lp_status"] == "已掌握"
    assert hits == [str(lp_id)]
    lp = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": lp_id},
    )
    assert lp["status"] == "已掌握"
    assert (await db.q(  # 判过不走复习回流（AC-009-1 无 dispatch 尾件）
        "SELECT id FROM job_task WHERE type = 'review_dispatch' AND user_id = :user_id", {}
    )) == []


async def test_ac009_not_mastered_revert(db_conn):
    """AC-009-2：判定 not_mastered → lp 未学回流、不入复习队列、无钩子触发。"""
    lp_id = await make_lp("待检")
    cid = await _open_on(lp_id, _SOCRATIC_PLAN)
    judge = {
        "result": "not_mastered",
        "judge_signals": {"consistency": 0.2, "recall_completeness": 0.1},
        "judge_summary": "场次里讲偏了",
    }
    set_transport(JudgeTransport([judge]))
    try:
        out = await check_complete.complete_check(cid, None)
    finally:
        set_transport(UNREACHABLE)

    assert out["result"] == "not_mastered" and out["lp_status"] == "未学"
    lp = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": lp_id},
    )
    assert lp["status"] == "未学"
    calls = await db.q(
        "SELECT id FROM job_task WHERE type = 'review_dispatch' AND user_id = :user_id", {}
    )
    assert calls == []  # 回流不入复习队列（AC-009-2 不排期）


# --------------------------------------------------------------------------- #
# AC-010-1：进行中互斥（#25）；AC-010-2：中止恢复待检可重开
# --------------------------------------------------------------------------- #
async def test_ac010_mutex_and_abort_revert(db_conn):
    lp_id = await make_lp("待检")
    cid = await _open_on(lp_id, _SOCRATIC_PLAN)

    # AC-010-1：同 lp 二次开检 → #25（details.check_id 供续入）
    with pytest.raises(AppError) as ei:
        await check_service.start_check(lp_id, None)
    err = ei.value
    assert err.code.name == "CHECK_ALREADY_RUNNING" and err.http_status == 409  # #25
    assert err.details["check_id"] == cid

    # AC-010-2：abort → 同事务 session aborted + lp 检中→待检
    out = await check_abort.abort_check(cid)
    sess = await db.q_one(
        "SELECT status FROM check_session WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    lp = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": lp_id},
    )
    assert sess["status"] == "aborted" and out["status"] == "aborted" and lp["status"] == "待检"

    # 中止后同检不可续（#27）；lp 回待检 → 全新检可开（AC-010-2 恢复面）
    with pytest.raises(AppError) as ei2:
        await check_turns.turns_preflight(cid, "还能继续吗")
    assert ei2.value.code.name == "CHECK_ABORTED"  # #27
    again = await _open_on(lp_id, _SOCRATIC_PLAN)
    assert again != cid


async def test_finished_and_abort_faces(db_conn):
    """#50 finished 收口面（answers/turns 拒绝）；#26 全通道 404。"""
    lp_id = await make_lp("待检")
    cid = await _open_on(lp_id, _QUIZ_PLAN, "quiz")

    await check_answers.submit_answer(cid, "q1", 1)
    set_transport(JudgeTransport([_JUDGE_MASTERED]))
    try:
        await check_complete.complete_check(cid, None)
    finally:
        set_transport(UNREACHABLE)

    with pytest.raises(AppError) as ei:
        await check_answers.submit_answer(cid, "q2", 0)
    assert ei.value.code.name == "CHECK_NOT_RUNNING"  # #50
    with pytest.raises(AppError) as ei2:
        await check_turns.turns_preflight(cid, "补一轮")
    assert ei2.value.code.name == "CHECK_NOT_RUNNING"  # #50

    # #26：检不存在 → turns/answers/complete/abort/GET 五通道 404
    with pytest.raises(AppError) as e1:
        await check_turns.turns_preflight(cid + 999, "x")
    with pytest.raises(AppError) as e2:
        await check_answers.submit_answer(cid + 999, "q1", 0)
    with pytest.raises(AppError) as e3:
        await check_complete.complete_check(cid + 999, None)
    with pytest.raises(AppError) as e4:
        await check_complete.get_check(cid + 999)
    with pytest.raises(AppError) as e5:
        await check_abort.abort_check(cid + 999)
    for e in (e1, e2, e3, e4, e5):
        assert e.value.code.name == "CHECK_NOT_FOUND"


async def test_answers_out_of_set_qid_422(db_conn):
    """T-057 验收 1 后端面：题集外 qid → 422 #1（前端预拦截同一语义）。"""
    lp_id = await make_lp("待检")
    cid = await _open_on(lp_id, _QUIZ_PLAN, "quiz")
    with pytest.raises(AppError) as ei:
        await check_answers.submit_answer(cid, "q999", 0)
    err = ei.value
    assert err.code == ErrorCode.VALIDATION_ERROR and err.http_status == 422  # #1
    assert err.details["qid"] == "q999"
    with pytest.raises(AppError) as ei2:
        await check_answers.submit_answer(cid, "q1", 5)
    assert ei2.value.code == ErrorCode.VALIDATION_ERROR  # #1 answer_index 越界
    row = await db.q_one(
        "SELECT transcript FROM check_session WHERE id = :cid AND user_id = :user_id", {"cid": cid}
    )
    assert row["transcript"] is None  # 失败不写作答记录


async def test_state_edge_29_invalid_transition(db_conn):
    """#29：非白名单边（待检→已掌握）拒绝；白名单边（③ 待检→检中、⑥ 检中→已掌握）可达。"""
    lp_id = await make_lp("待检")
    with pytest.raises(AppError) as ei:
        await status_machine.update_lp_status(lp_id, "已掌握")  # 待检→已掌握：跳开检中
    assert ei.value.code.name == "INVALID_STATE_TRANSITION"  # #29
    assert ei.value.details["from"] == "待检" and ei.value.details["to"] == "已掌握"

    got = await status_machine.update_lp_status(lp_id, "检中")  # 边 ③（开检即走这条）
    assert got == "待检"
    got2 = await status_machine.update_lp_status(lp_id, "已掌握")  # 边 ⑥（判定掌握）
    assert got2 == "检中"
    row = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id", {"lp": lp_id}
    )
    assert row["status"] == "已掌握"


async def test_complete_without_transport_ai_unavailable(db_conn):
    """#21：AI 判定通道不可达 → AI_UNAVAILABLE，不落判定（可重 complete）。"""
    lp_id = await make_lp("待检")
    cid = await _open_on(lp_id, _SOCRATIC_PLAN)
    set_transport(UNREACHABLE)
    with pytest.raises(AppError) as ei:
        await check_complete.complete_check(cid, None)
    assert ei.value.code.name == "AI_UNAVAILABLE"  # #21
    sess = await db.q_one(
        "SELECT status, result FROM check_session WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    assert sess["status"] == "running" and sess["result"] is None


async def test_complete_hook_raise_rolls_back(db_conn):
    """验收 2 事务回滚：钩子中途抛错 → tx 全回滚（状态不半迁，回 running 快照）。"""
    lp_id = await make_lp("待检")
    cid = await _open_on(lp_id, _SOCRATIC_PLAN)

    async def _boom(lp: dict[str, Any]) -> None:
        raise RuntimeError("订阅方炸了")

    check_hooks._CHECK_MASTERED_HOOKS.append(_boom)
    set_transport(JudgeTransport([_JUDGE_MASTERED]))
    try:
        with pytest.raises(RuntimeError):
            await check_complete.complete_check(cid, None)
    finally:
        set_transport(UNREACHABLE)

    sess = await db.q_one(
        "SELECT status, result, judge_signals, finished_at FROM check_session "
        "WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    assert sess["status"] == "running"  # 回滚到 running 前快照
    assert sess["result"] is None and sess["judge_signals"] is None
    assert sess["finished_at"] is None
    lp = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": lp_id},
    )
    assert lp["status"] == "检中"  # 迁移被回滚（不半迁）
