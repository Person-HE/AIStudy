"""T-058 judge 判定聚合（R2 + B12 judge_signals 字段级 + schema 闸 + 覆写口径）。

映射表（规则→测试落点）：
- rule 5（B12）：judge_signals 落库**恰含四字段**（consistency/recall_completeness/
  turns/latency_ms）+ judge_summary 非空；无旧结构键（suggested_status/missed_kps/
  evidence/confidence）→ test_judge_signals_exact_shape_b12。
- R2（rule 3）：无 evidence（consistency/recall_completeness 缺失）→ 不判过——
  重试 1 次→仍缺→#28 500，不写 result、lp 不迁移、钩子零触发
  → test_r2_no_evidence_never_masters。
- schema 闸（#23）：result 枚举非法 / judge_summary 空 → AI_OUTPUT_INVALID，
  session 保持 running 可重 complete → test_judge_schema_gate_23。
- 覆写口径（rule 2b）：turns=对话轮+作答数（AI 报值不采用）、latency_ms 服务端实测
  （AI 报负值/虚高不采用）→ test_judge_latency_and_turns_server_override。
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db, hooks as check_hooks
from app.core.errors import AppError
from app.modules.check import answers as check_answers
from app.modules.check import complete as check_complete
from app.modules.check import service as check_service
from tests.conftest import UNREACHABLE, make_lp


class JudgeTransport:
    """决策点⑥假 transport：complete 按调用序列返回 JSON 文本。"""

    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self._payloads = payloads
        self.n = 0

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        idx = min(self.n, len(self._payloads) - 1)
        self.n += 1
        return TransportResult(
            text=json.dumps(self._payloads[idx], ensure_ascii=False), tokens_in=1, tokens_out=1
        )

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("T-058 判定不应用流式通道")


class PlanTransport:
    """决策点⑤假 transport：complete 固定返回 Quiz ModePlan JSON。"""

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


_SOCRATIC_PLAN = {"mode": "socratic", "opening": "先讲讲你理解的定义？"}
_QUIZ_PLAN = {
    "mode": "quiz",
    "questions": [
        {"qid": "q1", "stem": "1+1=?", "options": ["1", "2"], "answer_index": 1},
        {"qid": "q2", "stem": "2+2=?", "options": ["3", "4"], "answer_index": 1},
    ],
}
_JUDGE = {
    "result": "mastered",
    "judge_signals": {"consistency": 0.9, "recall_completeness": 0.8, "turns": 2},
    "judge_summary": "复述完整，判定掌握",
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


async def _open_quiz() -> tuple[int, int]:
    """quiz 检 + 两作答（turns 聚合=2），返回 (check_id, lp_id)。"""
    lp_id = await make_lp("待检")
    set_transport(PlanTransport(_QUIZ_PLAN))
    try:
        out = await check_service.start_check(lp_id, "quiz")
    finally:
        set_transport(UNREACHABLE)
    cid = int(out["check_id"])
    await check_answers.submit_answer(cid, "q1", 1)
    await check_answers.submit_answer(cid, "q2", 0)
    return cid, lp_id


async def _lp_status(lp_id: int) -> str:
    row = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id", {"lp": lp_id}
    )
    return str(row["status"])


async def _session(cid: int) -> dict[str, Any]:
    row = await db.q_one(
        "SELECT status, result, judge_signals, judge_summary FROM check_session "
        "WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    return dict(row)


async def test_judge_signals_exact_shape_b12(db_conn):
    """B12：judge_signals 恰四字段 + summary 非空 + 无旧结构键。"""
    cid, lp_id = await _open_quiz()
    hook_hits: list[str] = []

    @check_hooks.register_check_mastered
    async def _rec(lp: dict[str, Any]) -> None:
        hook_hits.append(str(lp["lp_id"]))

    set_transport(JudgeTransport([_JUDGE]))
    try:
        out = await check_complete.complete_check(cid, "补充说明：本质是对应关系")
    finally:
        set_transport(UNREACHABLE)

    assert out["result"] == "mastered"
    sig = out["judge_signals"]
    assert set(sig.keys()) == {  # 恰四字段（B12；多一字段/少一字段都算失败）
        "consistency", "recall_completeness", "turns", "latency_ms"
    }
    assert not set(sig.keys()) & {"suggested_status", "missed_kps", "evidence", "confidence"}
    assert 0.0 <= sig["consistency"] <= 1.0 and 0.0 <= sig["recall_completeness"] <= 1.0
    assert sig["turns"] == 2  # 对话轮 0 + 作答 2（服务端聚合口径）
    assert isinstance(sig["latency_ms"], int) and sig["latency_ms"] >= 0
    assert out["judge_summary"].strip() == "复述完整，判定掌握"  # 非空（B12）

    row = (await _session(cid))["judge_signals"]
    persisted = json.loads(row)
    assert persisted == sig  # 落库与回放一致
    assert hook_hits == [str(lp_id)]
    assert await _lp_status(lp_id) == "已掌握"


async def test_r2_no_evidence_never_masters(db_conn):
    """R2：无 evidence（两信号均缺失）→ 不判过：重试 1 次→仍缺→#28（500）。

    不写 result、不迁移、钩子零触发；session 保持 running（AI 修好可重判）。
    """
    lp_id = await make_lp("待检")
    set_transport(PlanTransport(_SOCRATIC_PLAN))
    try:
        out = await check_service.start_check(lp_id, None)
    finally:
        set_transport(UNREACHABLE)
    cid = int(out["check_id"])

    hook_hits: list[str] = []

    @check_hooks.register_check_mastered
    async def _rec(lp: dict[str, Any]) -> None:
        hook_hits.append(str(lp["lp_id"]))

    bad = {  # 缺一致性/召回（judge_signals None）
        "result": "mastered",
        "judge_signals": {"consistency": None, "recall_completeness": None},
        "judge_summary": "依据不足",
    }
    transport = JudgeTransport([bad])  # 重试复用同 payload → 仍缺
    set_transport(transport)
    try:
        with pytest.raises(AppError) as ei:
            await check_complete.complete_check(cid, None)
    finally:
        set_transport(UNREACHABLE)

    assert ei.value.code.name == "JUDGE_SIGNAL_MISSING"  # #28（R2 守卫）
    assert ei.value.http_status == 500
    assert transport.n == 2  # 重试恰 1 次
    sess = await _session(cid)
    assert sess["status"] == "running" and sess["result"] is None
    assert hook_hits == []  # 无依据不迁移、不触钩子
    assert await _lp_status(lp_id) == "检中"


async def test_judge_schema_gate_23(db_conn):
    """schema 闸：result 枚举非法 / judge_summary 空 → #23；session 保持 running。"""
    lp_id = await make_lp("待检")
    set_transport(PlanTransport(_SOCRATIC_PLAN))
    try:
        out = await check_service.start_check(lp_id, None)
    finally:
        set_transport(UNREACHABLE)
    cid = int(out["check_id"])

    cases = [
        {"result": "学崩了", "judge_signals": {}, "judge_summary": "结构外文"},  # 枚举非法
        {"result": "mastered", "judge_signals": {}, "judge_summary": ""},  # summary 必填非空
        {"result": "mastered", "judge_signals": {}},  # summary 缺失
    ]
    transport = JudgeTransport(cases)
    set_transport(transport)
    try:
        with pytest.raises(AppError) as ei:
            await check_complete.complete_check(cid, None)
        assert ei.value.code.name == "AI_OUTPUT_INVALID"  # #23
        transport.n = 1
        with pytest.raises(AppError) as ei2:
            await check_complete.complete_check(cid, None)
        assert ei2.value.code.name == "AI_OUTPUT_INVALID"  # #23（summary 空串）
        transport.n = 2
        with pytest.raises(AppError) as ei3:
            await check_complete.complete_check(cid, None)
        assert ei3.value.code.name == "AI_OUTPUT_INVALID"  # #23（summary 缺失）
    finally:
        set_transport(UNREACHABLE)

    sess = await _session(cid)
    assert sess["status"] == "running" and sess["result"] is None  # 可重 complete
    assert await _lp_status(lp_id) == "检中"  # 不迁移


async def test_judge_latency_and_turns_server_override(db_conn):
    """覆写口径：turns/latency_ms 服务端统计，AI 报值不采用（虚高拒收）。"""
    cid, _lp_id = await _open_quiz()
    lying = {
        "result": "mastered",
        "judge_signals": {"consistency": 0.8, "recall_completeness": 0.7,
                          "turns": 999, "latency_ms": 123456789},
        "judge_summary": "虚报轮次与耗时",
    }
    set_transport(JudgeTransport([lying]))
    try:
        out = await check_complete.complete_check(cid, None)
    finally:
        set_transport(UNREACHABLE)

    sig = out["judge_signals"]
    assert sig["turns"] == 2  # AI 报 999 不采用（服务端聚合轮数）
    assert (  # 服务端实测耗时（transport 即返 → 远小于虚报值）
        isinstance(sig["latency_ms"], int) and 0 <= sig["latency_ms"] < 123456789
    )
