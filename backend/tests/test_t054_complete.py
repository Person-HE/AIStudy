"""T-054 判定与状态迁移事务（05-checking-domain.md T-054 验收 5 条 + 钩子/GET 面）。

映射表（规则→测试落点）：
- 验收 1：mastered → lp '已掌握' + emit_check_mastered 钩子全跑一次；再 complete
  → 200 幂等不重跑（钩子计数不变）。
- 验收 2：not_mastered → lp '未学'（AC-009-2 回流；不入复习队列——无 dispatch 断言）。
- 验收 3：judge_signals 落库恰含 consistency/recall_completeness/turns/latency_ms 四字段
  + judge_summary 非空（B12；无旧结构键——suggested_status/missed_kps/evidence/confidence）。
- 验收 4：signals 缺失 → 重试 1 次 → 仍缺 → #28 且不写 result、lp 不迁移、session 仍 running。
- 验收 5：AI 输出不合 schema（重试后仍坏）→ #23 且不落判定（session 保持 running）。
- 边界：aborted → #27；检不存在 → #26；GET 面 result/judge_signals 仅 finished；
  final_answer 入 transcript（user 行）；钩子抛错 → tx 回滚状态不半迁（T-058 联测面）。
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core import hooks as check_hooks
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.check import complete as check_complete
from app.modules.check import service as check_service
from tests.conftest import UNREACHABLE, make_lp


@pytest.fixture(autouse=True)
def _guard():
    set_transport(UNREACHABLE)
    reset_circuit()
    saved = list(check_hooks._CHECK_MASTERED_HOOKS)
    check_hooks._CHECK_MASTERED_HOOKS.clear()
    yield
    check_hooks._CHECK_MASTERED_HOOKS.clear()
    check_hooks._CHECK_MASTERED_HOOKS.extend(saved)
    set_transport(UNREACHABLE)
    reset_circuit()


class JudgeTransport:
    """决策点⑤+⑥复用假 transport：complete 按调用序返回 JSON 文本。"""

    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self._payloads = payloads
        self.calls = 0

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        idx = min(self.calls, len(self._payloads) - 1)
        self.calls += 1
        return TransportResult(
            text=json.dumps(self._payloads[idx], ensure_ascii=False), tokens_in=1, tokens_out=1
        )

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("T-054 不应用流式通道")


_SOCRATIC_PLAN = {"mode": "socratic", "opening": "说说你的理解？"}
_QUIZ_PLAN = {
    "mode": "quiz",
    "questions": [{"qid": "q1", "stem": "1+1=?", "options": ["1", "2"], "answer_index": 1}],
}
_BAD_JUDGE = {
    "result": "mastered",
    "judge_signals": {"consistency": None, "recall_completeness": None},
    "judge_summary": "依据不足",
}
_JUDGE = {
    "result": "mastered",
    "judge_signals": {"consistency": 0.9, "recall_completeness": 0.8, "turns": 1},
    "judge_summary": "复述完整，判定掌握",
}


async def _open(mode: str | None, plan: dict[str, Any]) -> dict[str, Any]:
    lp = await make_lp("待检")
    set_transport(JudgeTransport([plan]))
    try:
        out = await check_service.start_check(lp, mode)
    finally:
        set_transport(UNREACHABLE)
    return {"check_id": out["check_id"], "lp_id": lp}


# --------------------------------------------------------------------------- #
# 验收 1：mastered → 已掌握 + 钩子一次；再 complete 幂等
# --------------------------------------------------------------------------- #
async def test_mastered_migrates_and_hooks_once(db_conn):
    opened = await _open("socratic", _SOCRATIC_PLAN)
    cid = opened["check_id"]
    seen: list[str] = []

    @check_hooks.register_check_mastered
    async def _rec(lp: dict[str, Any]) -> None:
        seen.append(str(lp["lp_id"]))

    set_transport(JudgeTransport([_JUDGE]))
    try:
        out = await check_complete.complete_check(cid, "我认为本质是对应关系")
    finally:
        set_transport(UNREACHABLE)

    assert out["result"] == "mastered" and out["lp_status"] == "已掌握"
    assert seen == [str(opened["lp_id"])]  # 钩子恰一次
    lp = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": opened["lp_id"]},
    )
    assert lp["status"] == "已掌握"
    sess = await db.q_one(
        "SELECT status, result, judge_signals, judge_summary, finished_at, transcript "
        "FROM check_session WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    assert sess["status"] == "finished" and sess["finished_at"] is not None
    signals = json.loads(sess["judge_signals"])
    assert set(signals.keys()) == {
        "consistency", "recall_completeness", "turns", "latency_ms"
    }  # 恰四字段（B12）
    assert signals["latency_ms"] >= 0
    assert signals["turns"] == 0  # 本用例无对话轮/无作答（聚合口径）
    assert sess["judge_summary"] == "复述完整，判定掌握"
    rows = await db.q(
        "SELECT role, content FROM ai_conversation WHERE ref_type='check' AND ref_id=:cid "
        "AND user_id = :user_id AND content = '我认为本质是对应关系'",
        {"cid": cid},
    )
    assert rows and rows[0]["role"] == "user"  # final_answer 入 transcript（rule 1）

    # 再 complete → 200 幂等回放（不重放迁移/钩子）
    set_transport(JudgeTransport([_JUDGE]))
    try:
        again = await check_complete.complete_check(cid, None)
    finally:
        set_transport(UNREACHABLE)
    assert again["result"] == "mastered" and again["judge_signals"] == signals
    assert seen == [str(opened["lp_id"])]  # 不重复


# --------------------------------------------------------------------------- #
# 验收 2：not_mastered → 未学回流
# --------------------------------------------------------------------------- #
async def test_not_mastered_reverts_to_unlearned(db_conn):
    opened = await _open("socratic", _SOCRATIC_PLAN)
    judge = {
        "result": "not_mastered",
        "judge_signals": {"consistency": 0.2, "recall_completeness": 0.1},
        "judge_summary": "复述偏题，未掌握",
    }
    set_transport(JudgeTransport([judge]))
    try:
        out = await check_complete.complete_check(opened["check_id"], None)
    finally:
        set_transport(UNREACHABLE)

    assert out["result"] == "not_mastered" and out["lp_status"] == "未学"
    lp = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": opened["lp_id"]},
    )
    assert lp["status"] == "未学"  # AC-009-2 回流（不入复习队列）
    calls = await db.q(
        "SELECT id FROM job_task WHERE type = 'review_dispatch' AND user_id = :user_id", {}
    )
    assert calls == []  # 未掌握不排期复习


# --------------------------------------------------------------------------- #
# 验收 4：signals 缺失 → #28 且不落判定
# --------------------------------------------------------------------------- #
async def test_missing_signals_28_guard(db_conn):
    opened = await _open("socratic", _SOCRATIC_PLAN)
    cid = opened["check_id"]
    set_transport(JudgeTransport([_BAD_JUDGE]))  # 重试复用同 payload → 仍缺
    try:
        with pytest.raises(AppError) as ei:
            await check_complete.complete_check(cid, None)
    finally:
        set_transport(UNREACHABLE)

    assert ei.value.code.name == "JUDGE_SIGNAL_MISSING" and ei.value.http_status == 500
    sess = await db.q_one(
        "SELECT status, result, judge_signals FROM check_session "
        "WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    assert sess["status"] == "running" and sess["result"] is None
    assert sess["judge_signals"] is None  # rolling 未被终判覆写（无轮无判定）
    lp = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": opened["lp_id"]},
    )
    assert lp["status"] == "检中"  # 不迁移


# --------------------------------------------------------------------------- #
# 验收 5：schema 失败 → #23 不落判定
# --------------------------------------------------------------------------- #
async def test_schema_fail_23_no_flag(db_conn):
    opened = await _open("socratic", _SOCRATIC_PLAN)
    cid = opened["check_id"]
    bad = {"result": "学崩了", "judge_signals": {}, "judge_summary": "结构外文"}  # 枚举非法
    set_transport(JudgeTransport([bad]))
    try:
        with pytest.raises(AppError) as ei:
            await check_complete.complete_check(cid, None)
    finally:
        set_transport(UNREACHABLE)
    assert ei.value.code.name == "AI_OUTPUT_INVALID"
    sess = await db.q_one(
        "SELECT status, result FROM check_session WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    assert sess["status"] == "running" and sess["result"] is None  # 可重 complete


# --------------------------------------------------------------------------- #
# quiz 面聚合 + GET 面 + aborted/404
# --------------------------------------------------------------------------- #
async def test_quiz_turns_aggregate_and_get_face(db_conn):
    opened = await _open("quiz", _QUIZ_PLAN)
    cid = opened["check_id"]

    got2 = await check_complete.get_check(cid)
    assert got2["status"] == "running"
    assert "result" not in got2 and "finished_at" not in got2

    from app.modules.check import answers as check_answers

    await check_answers.submit_answer(cid, "q1", 1)

    set_transport(JudgeTransport([_JUDGE]))
    try:
        out = await check_complete.complete_check(cid, None)
    finally:
        set_transport(UNREACHABLE)
    assert out["judge_signals"]["turns"] == 0 + 1  # 对话轮 0 + 作答 1（聚合口径）

    got = await check_complete.get_check(cid)
    assert set(got.keys()) >= {
        "check_id", "lp_id", "mode", "mode_source", "status", "result",
        "judge_signals", "started_at", "finished_at",
    }
    assert got["result"] == "mastered" and got["status"] == "finished"


async def test_complete_on_aborted_missing(db_conn):
    opened = await _open("socratic", _SOCRATIC_PLAN)
    cid = opened["check_id"]
    await db.execute(
        "UPDATE check_session SET status = 'aborted' WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    with pytest.raises(AppError) as ei:
        await check_complete.complete_check(cid, None)
    assert ei.value.code.name == "CHECK_ABORTED"  # #27

    with pytest.raises(AppError) as ei2:
        await check_complete.get_check(cid + 999)
    assert ei2.value.code.name == "CHECK_NOT_FOUND"  # #26
