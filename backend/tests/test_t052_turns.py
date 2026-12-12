"""T-052 对话检 turns（05-checking-domain.md T-052 验收 3 条 + 边界面）。

映射表（规则→测试落点）：
- 验收 1：SSE token 连续 → done 帧恰含 turn_index+signals 两字段（signals 恰
  consistency/recall_completeness 两键）；ai_conversation user+ai 两行 ref_type='check'、
  ref_id=check_id、同 session_id；rolling 缓存落 check_session.judge_signals。
- 验收 2：连续 2 轮未命中 → 第 3 轮 prompt header hint_level+1（本地启发式计连击；
  冷却 HINT_COOLDOWN_MS 常量闸）。
- 验收 3：双 turn 并发 409 #49；AI 挂 → error 帧 #21、user 行保留、session 保持
  running、锁释放可续。
- 边界：quiz mode → 422 #1；aborted → 409 #27；finished → 409 #50；检不存在 →
  404 #26；body 空/超长 → 422（B17.9）。
"""
from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import LLMUnavailable, reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.check import service as check_service
from app.modules.check import turns as check_turns
from tests.conftest import UNREACHABLE, make_lp


async def _noop_worker(*args: Any, **kwargs: Any) -> None:  # noqa: RUF029
    return None


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t052.db")
    monkeypatch.setattr(main_mod, "run_worker", _noop_worker)
    monkeypatch.setattr("app.config.settings.data_dir", tmp_path / "files")
    with TestClient(main_mod.app) as c:
        yield c


@pytest.fixture(autouse=True)
def _turns_guard():
    set_transport(UNREACHABLE)
    reset_circuit()
    check_turns._TURN_ACTIVE.clear()
    yield
    set_transport(UNREACHABLE)
    reset_circuit()
    check_turns._TURN_ACTIVE.clear()


class CheckTransport:
    """检域双用途假 transport：complete=决策点⑤ ModePlan；stream=token 块或失败。"""

    def __init__(
        self,
        *,
        plan: dict[str, Any],
        chunks: list[str] | None = None,
        stream_fail: Exception | None = None,
    ) -> None:
        self._plan = plan
        self._chunks = chunks or []
        self._sf = stream_fail
        self.complete_calls = 0
        self.stream_calls = 0
        self.stream_messages: list[list[dict[str, str]]] = []

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        self.complete_calls += 1
        return TransportResult(text=json.dumps(self._plan, ensure_ascii=False), tokens_in=1, tokens_out=1)

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        self.stream_calls += 1
        self.stream_messages.append([dict(m) for m in messages])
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


_SOCRATIC_PLAN = {"mode": "socratic", "opening": "先说说你理解的定义？"}
_QUIZ_PLAN = {
    "mode": "quiz",
    "questions": [{"qid": "q1", "stem": "1+1=?", "options": ["1", "2"], "answer_index": 1}],
}


async def _open_socratic() -> int:
    """开一个 socratic 会话（决策点⑤由 PlanTransport 承接），返回 check_id。"""
    lp = await make_lp("待检")
    set_transport(CheckTransport(plan=_SOCRATIC_PLAN))
    try:
        out = await check_service.start_check(lp, None)
    finally:
        set_transport(UNREACHABLE)
    return int(out["check_id"])


# --------------------------------------------------------------------------- #
# 验收 1：token 连续 → done{turn_index, signals}
# --------------------------------------------------------------------------- #
async def test_turns_stream_done_frame_and_rows(db_conn):
    cid = await _open_socratic()
    transport = CheckTransport(plan=_SOCRATIC_PLAN, chunks=["先想", "一下", "定义", "的", "前提。"])
    set_transport(transport)
    try:
        ctx = await check_turns.turns_preflight(cid, "定义是刻画两个变量对应关系的方式")
        body = await _collect(check_turns.turn_gen(ctx, "定义是刻画两个变量对应关系的方式"))
    finally:
        set_transport(UNREACHABLE)

    events = parse_sse(body)
    assert [e for e, _ in events] == ["token"] * 5 + ["done"]
    _, done = events[-1]
    assert set(done.keys()) == {"turn_index", "signals"}  # 恰两字段（契约 §6）
    assert done["turn_index"] == 1
    assert set(done["signals"].keys()) == {"consistency", "recall_completeness"}
    assert 0.0 <= done["signals"]["consistency"] <= 1.0

    rows = await db.q(
        "SELECT session_id, ref_type, ref_id, role, content FROM ai_conversation "
        "WHERE user_id = :user_id AND ref_type = 'check' AND ref_id = :cid ORDER BY id",
        {"cid": cid},
    )
    assert [r["role"] for r in rows] == ["user", "ai"]
    assert rows[0]["session_id"] == rows[1]["session_id"]  # 每轮问答对同组
    assert rows[1]["content"] == "先想一下定义的前提。"

    sess = await db.q_one(
        "SELECT judge_signals FROM check_session WHERE id = :cid AND user_id = :user_id", {"cid": cid}
    )
    rolling = json.loads(sess["judge_signals"])
    assert rolling["turns"] == 1 and "hint_level" in rolling  # 滚动缓存（rule 6）


# --------------------------------------------------------------------------- #
# 验收 2：连续 2 轮未命中 → 第 3 轮 hint_level+1
# --------------------------------------------------------------------------- #
async def test_miss_streak_raises_hint_level(db_conn):
    cid = await _open_socratic()
    transport = CheckTransport(plan=_SOCRATIC_PLAN, chunks=["嗯，", "继续。"])
    set_transport(transport)
    try:
        for i in range(3):
            ctx = await check_turns.turns_preflight(cid, f"完全无关的输入甲乙丙{int(i)}")
            body = await _collect(check_turns.turn_gen(ctx, f"完全无关的输入甲乙丙{int(i)}"))
            if i < 2:
                assert json.loads(body.split("event: done\ndata: ")[-1])["signals"][
                    "consistency"
                ] < 0.34
    finally:
        set_transport(UNREACHABLE)

    assert transport.stream_calls == 3
    headers = [
        next(m["content"] for m in msgs if "具体任务：对话检追问" in m["content"])
        for msgs in transport.stream_messages
    ]
    assert "hint_level=0" in headers[0]
    assert "hint_level=0" in headers[1]  # 连击=1 未达 2
    assert "hint_level=1" in headers[2]  # 第 3 轮自动 +1（rule 3）


async def test_hit_resets_miss_streak(db_conn):
    """命中重置连击：miss→hit→miss→miss → 第 5 轮才抬升（连续 2 轮未命中才 +1）。"""
    cid = await _open_socratic()
    transport = CheckTransport(plan=_SOCRATIC_PLAN, chunks=["好的。"])
    set_transport(transport)
    try:
        inputs = ["无关输入甲乙", "lp 定义复述", "无关输入甲乙", "无关输入丙丁", "继续无关戊己"]
        for text in inputs:
            ctx = await check_turns.turns_preflight(cid, text)
            await _collect(check_turns.turn_gen(ctx, text))
    finally:
        set_transport(UNREACHABLE)
    assert transport.stream_calls == 5
    headers = [
        next(m["content"] for m in msgs if "具体任务：对话检追问" in m["content"])
        for msgs in transport.stream_messages
    ]
    assert all(f"hint_level=0" in h for h in headers[:4])
    assert "hint_level=1" in headers[4]  # 连续 2 轮未命中（3、4 轮）→ 第 5 轮 +1


# --------------------------------------------------------------------------- #
# 验收 3：并发 409 #49 / AI 挂 error 帧可续
# --------------------------------------------------------------------------- #
async def test_double_turn_busy_409(db_conn):
    cid = await _open_socratic()
    ctx = await check_turns.turns_preflight(cid, "第一轮")
    with pytest.raises(AppError) as ei:
        await check_turns.turns_preflight(cid, "第二轮")
    assert ei.value.code.name == "CHECK_TURN_BUSY" and ei.value.http_status == 409
    assert ei.value.details["check_id"] == cid
    check_turns.turn_release(cid)  # 收尾


async def test_ai_fail_error_frame_session_resumable(db_conn):
    cid = await _open_socratic()
    transport = CheckTransport(plan=_SOCRATIC_PLAN, stream_fail=LLMUnavailable("boom"))
    set_transport(transport)
    try:
        ctx = await check_turns.turns_preflight(cid, "说说你的理解")
        body = await _collect(check_turns.turn_gen(ctx, "说说你的理解"))
    finally:
        set_transport(UNREACHABLE)

    events = parse_sse(body)
    assert events[-1][0] == "error"
    assert events[-1][1]["code"] == "AI_UNAVAILABLE"  # #21
    assert all(e != "token" for e, _ in events)

    rows = await db.q(
        "SELECT role FROM ai_conversation WHERE ref_type = 'check' AND ref_id = :cid "
        "AND user_id = :user_id ORDER BY id",
        {"cid": cid},
    )
    assert [r["role"] for r in rows] == ["user"]  # user 行保留、无 assistant 行

    sess = await db.q_one(
        "SELECT status FROM check_session WHERE id = :cid AND user_id = :user_id", {"cid": cid}
    )
    assert sess["status"] == "running"  # 可续
    ctx2 = await check_turns.turns_preflight(cid, "再试一轮")  # 锁已释放（不 409 #49）
    check_turns.turn_release(cid)
    assert ctx2["check_id"] == cid


# --------------------------------------------------------------------------- #
# 边界面：模式不符 / aborted / finished / 404
# --------------------------------------------------------------------------- #
async def test_turns_on_quiz_mode_422(db_conn):
    lp = await make_lp("待检")
    set_transport(CheckTransport(plan=_QUIZ_PLAN))
    try:
        out = await check_service.start_check(lp, "quiz")
    finally:
        set_transport(UNREACHABLE)
    with pytest.raises(AppError) as ei:
        await check_turns.turns_preflight(int(out["check_id"]), "答题不是这样")
    assert ei.value.code == ErrorCode.VALIDATION_ERROR and ei.value.http_status == 422
    assert ei.value.details["mode"] == "quiz"


async def test_turns_on_aborted_finished_missing(db_conn):
    cid = await _open_socratic()
    await db.execute(
        "UPDATE check_session SET status = 'aborted' WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    with pytest.raises(AppError) as ei:
        await check_turns.turns_preflight(cid, "x")
    assert ei.value.code.name == "CHECK_ABORTED"  # #27

    await db.execute(
        "UPDATE check_session SET status = 'finished' WHERE id = :cid AND user_id = :user_id",
        {"cid": cid},
    )
    with pytest.raises(AppError) as ei2:
        await check_turns.turns_preflight(cid, "x")
    assert ei2.value.code.name == "CHECK_NOT_RUNNING"  # #50

    with pytest.raises(AppError) as ei3:
        await check_turns.turns_preflight(cid + 999, "x")
    assert ei3.value.code.name == "CHECK_NOT_FOUND"  # #26


def test_turn_body_validation():
    """body 空/超长 → 422（B17.9 面；契约 §6 {content:str(1..2000)}）。"""
    from pydantic import ValidationError as PydValidationError

    from app.modules.check.schema import TurnIn

    with pytest.raises(PydValidationError):
        TurnIn(content="")
    with pytest.raises(PydValidationError):
        TurnIn(content="x" * 2001)
    assert TurnIn(content="x" * 2000).content == "x" * 2000
