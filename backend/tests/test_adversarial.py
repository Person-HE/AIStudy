"""对抗性测试（doc-dd-testing S2 产出 · doc-dd-fix BUG-002 修复后转正参）：

目标=杀灭此前零覆盖的真实运行风险（决策点⑥并发收口）：
1) complete 双连发（用户"双击学完了"）：两次 200 / 判定落库恰一次 / 钩子恰一次。
   修复前（BUG-002，.dd/bug-log.md 有案）：共享单连接并发 BEGIN → 裸
   sqlite3.OperationalError("cannot start a transaction within a transaction") → 500。
   修复后（db.tx() 写事务按事件循环缓存锁串行化，方案 A）：后来者走 rowcount
   幂等护栏 → _finished_body 回放 200；判定/迁移/钩子恰各一次。
2) complete × abort 同发：终局一致性（finished+已掌握 / aborted+待检，无中间态）；
   输者按 T-054/T-055 收口码报错（complete 输 → #27 CHECK_ABORTED；
   abort 输 → #50 CHECK_NOT_RUNNING——修复前此分支被 xfail 口径掩盖）。

不再含 xfail 记录器：tx 嵌套崩溃回潮一律当场红。
"""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core import hooks as check_hooks
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.check import abort as check_abort
from app.modules.check import complete as check_complete
from app.modules.check import service as check_service
from tests.conftest import UNREACHABLE, make_lp

_JUDGE = {
    "result": "mastered",
    "judge_signals": {
        "consistency": 0.9,
        "recall_completeness": 0.8,
        "turns": 0,
        "latency_ms": 0,
    },
    "judge_summary": "对",
}
_JUDGE_x2 = [_JUDGE, _JUDGE]


class JudgeTransport:
    """决策点⑥假 transport（与 test_check.py 同构：按序回 JSON）。"""

    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self._payloads = list(payloads)

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        if not self._payloads:
            raise AssertionError("judge 调用次数超出注入档位")
        import json

        return TransportResult(text=json.dumps(self._payloads.pop(0), ensure_ascii=False))

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("complete 不应用流式通道")


class PlanTransport:
    """决策点⑤假 transport（开检用）。"""

    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        import json

        return TransportResult(text=json.dumps(self._payload, ensure_ascii=False))

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("开检不应用流式通道")


_SOCRATIC_PLAN = {"mode": "socratic", "opening": "说说你理解的循环不变量?"}


@pytest.fixture(autouse=True)
def _offline():
    set_transport(UNREACHABLE)
    reset_circuit()
    saved = list(check_hooks._CHECK_MASTERED_HOOKS)
    check_hooks._CHECK_MASTERED_HOOKS.clear()
    yield
    check_hooks._CHECK_MASTERED_HOOKS.clear()
    check_hooks._CHECK_MASTERED_HOOKS.extend(saved)
    set_transport(UNREACHABLE)
    reset_circuit()
    from app.modules.check import turns as check_turns

    check_turns._TURN_ACTIVE.clear()


async def _open(lp_id: int) -> int:
    set_transport(PlanTransport(_SOCRATIC_PLAN))
    try:
        out = await check_service.start_check(lp_id, None)
    finally:
        set_transport(UNREACHABLE)
    return int(out["check_id"])


def _is_tx_nest(exc: BaseException) -> bool:
    return "cannot start a transaction within a transaction" in str(exc)


def _reject_bare(results: list[Any]) -> list[Any]:
    """tx 嵌套崩溃回潮哨兵：并发面出现裸 sqlite 异常一律硬失败（不再 xfail）。"""
    bare = [r for r in results if not isinstance(r, (dict, AppError))]
    for r in bare:
        assert not _is_tx_nest(r), f"BUG-002 回潮：tx 嵌套崩溃复现 {r!r}"
    assert not bare, f"并发路径不应出现非预期异常 {bare!r}"
    return [r for r in results if isinstance(r, AppError)]


async def test_concurrent_double_complete_replays_finished(db_conn):
    """并发面：双发 complete → 两次 200 / 判定落库恰一次 / 钩子恰一次（不双发 exp）。"""
    lp_id = await make_lp("待检")
    cid = await _open(lp_id)

    hits: list[int] = []

    async def _hook(lp: dict[str, Any]) -> None:
        hits.append(int(lp["lp_id"]))  # emit_check_mastered 载荷键（complete.py emit）

    check_hooks._CHECK_MASTERED_HOOKS.append(_hook)
    set_transport(JudgeTransport(_JUDGE_x2))
    try:
        outs: list[Any] = await asyncio.gather(
            check_complete.complete_check(cid, None),
            check_complete.complete_check(cid, None),
        )
    finally:
        set_transport(UNREACHABLE)

    _reject_bare(outs)  # 哨兵：tx 嵌套崩溃即红
    assert all(isinstance(o, dict) and o["result"] == "mastered" for o in outs)  # 两次 200
    n = await db.scalar(
        "SELECT COUNT(*) FROM check_session WHERE id=:cid AND user_id=:user_id "
        "AND status='finished' AND judge_signals IS NOT NULL",
        {"cid": cid},
    )
    assert n == 1  # 判定落库恰一次
    lp = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id", {"lp": lp_id}
    )
    assert lp["status"] == "已掌握"  # 状态机边⑥恰走一次
    assert hits.count(lp_id) == 1  # check_mastered 钩子恰一次（不双发 exp/成就）


async def test_complete_abort_race_no_mixed_state(db_conn):
    """竞态一致性：complete × abort 同发 → 终局一致，无中间态、无判定行残留。"""
    lp_id = await make_lp("待检")
    cid = await _open(lp_id)

    set_transport(JudgeTransport([_JUDGE]))
    try:
        results: list[Any] = await asyncio.gather(
            check_complete.complete_check(cid, None),
            check_abort.abort_check(cid),
            return_exceptions=True,
        )
    finally:
        set_transport(UNREACHABLE)

    errs = _reject_bare(results)  # 哨兵：tx 嵌套崩溃即红
    oks = [r for r in results if isinstance(r, dict)]
    assert errs, "收口竞争必有输家（一处收口成功、另一处报收口码）"

    sess = await db.q_one(
        "SELECT status, result FROM check_session WHERE id = :cid AND user_id = :user_id", {"cid": cid}
    )
    lp = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id", {"lp": lp_id}
    )

    abort_won = any(r.get("status") == "aborted" for r in oks)
    if abort_won:
        assert sess["status"] == "aborted" and lp["status"] == "待检"
        assert all(e.code is ErrorCode.CHECK_ABORTED for e in errs)  # complete 输 → #27
        residual = await db.scalar(
            "SELECT COUNT(*) FROM check_session WHERE id=:cid AND user_id=:user_id "
            "AND status='aborted' AND result IS NULL",
            {"cid": cid},
        )
        assert residual == 1  # 判定行零残留（tx 回滚语义）
    else:
        assert sess["status"] == "finished" and lp["status"] == "已掌握"
        assert all(e.code is ErrorCode.CHECK_NOT_RUNNING for e in errs)  # abort 输 → #50（T-055 rule 4）
    assert sess["status"] in ("finished", "aborted")  # 恒定：无 running 半迁
