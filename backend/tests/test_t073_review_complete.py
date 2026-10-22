"""T-073 复习完成与微调（retune）单测（07-review-domain.md）。

映射表（任务→用例落点）：
- 验收 1 kept：result=kept、lp 需复习→已掌握（flows §2 边）、review_task done+
  ai_adjust 落列、next=档位后移 pending 新任务、mastery 落 lp。
- 验收 2 decayed：lp 保持需复习（矩阵自环不迁移）、mastery 下调落 lp、
  next=前一档更密集（due_at=now+档×ai_adjust 提前）。
- 验收 3 clamp：ai_adjust 3→2.0 / 0.3→0.5（rules「AI 只输出系数不越域」）；
  mastery 1.7→1.0。
- 验收 4 AI 挂：LLMUnavailable → #21 且 review_task 保持 pending 可重试
  （同任务重挂 transport 后 complete 成功）。
- 验收 5：重复 complete → 409 #33；不存在 → 404 #32；self_report>500 → 422 #1。
- exp 隔离 kept+2（成长 tx 分离，失败仅日志——T-062 rule 4 口径）。
- 空自省=（无）替身（self_report 缺省不炸 AI 输入）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import reset_circuit, set_transport
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.review import complete as review_complete
from tests.conftest import NOW, UNREACHABLE, make_lp

_ISO = "%Y-%m-%dT%H:%M:%SZ"


class RetuneTransport:
    """非流式替身：按序列回返 payloadJSON；raise_exc 优先（AI 挂路径）。"""

    def __init__(self, payloads: list[dict[str, Any]], *, exc: Exception | None = None) -> None:
        self._payloads = payloads
        self._exc = exc
        self.calls = 0

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False
    ) -> Any:
        self.calls += 1
        if self._exc is not None:
            raise self._exc
        idx = min(self.calls - 1, len(self._payloads) - 1)
        from app.ai_core.schemas import TransportResult

        return TransportResult(
            text=json.dumps(self._payloads[idx], ensure_ascii=False), tokens_in=1, tokens_out=1
        )

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("T-073 不应用流式通道")


@pytest.fixture(autouse=True)
def _circuit_guard():
    set_transport(UNREACHABLE)
    reset_circuit()
    yield
    set_transport(UNREACHABLE)
    reset_circuit()


async def _mk_task(lp_id: int, *, interval: str = "5m", due_sec: float = -60.0) -> int:
    tid = await db.scalar(
        "INSERT INTO review_task (user_id, lp_id, due_at, baseline_interval, ai_adjust, "
        "status, result, created_at, completed_at, deleted_at) "
        "VALUES (:user_id, :lp, :due, :iv, 1.0, 'pending', NULL, :now, NULL, NULL) RETURNING id",
        {
            "lp": lp_id,
            "due": (datetime.now(timezone.utc) + timedelta(seconds=due_sec)).strftime(_ISO),
            "iv": interval,
            "now": NOW,
        },
    )
    return int(tid)


async def _task_row(rid: int) -> dict:
    row = await db.q_one(
        "SELECT status, result, ai_adjust, due_at, completed_at FROM review_task "
        "WHERE user_id = :user_id AND id = :rid",
        {"rid": rid},
    )
    assert row is not None
    return row


# --------------------------------------------------------------------------- #
# 验收 1：kept 全链（判定+迁移+next+exp）
# --------------------------------------------------------------------------- #


async def test_kept_full_chain(db_conn):
    lp = await make_lp("需复习")
    tid = await _mk_task(lp, interval="12h")
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": 1.2, "mastery": 0.8}]))
    out = await review_complete.complete_review(tid, "全部记得，还能应用")
    assert out["result"] == "kept"
    assert out["mastery"] == 0.8
    assert out["lp_status"] == "已掌握"
    nxt = out["next"]
    assert set(nxt.keys()) == {"review_task_id", "due_at"}
    task = await _task_row(tid)
    assert task["status"] == "done" and task["result"] == "kept"
    assert task["ai_adjust"] == pytest.approx(1.2)
    assert task["completed_at"] is not None
    next_row = await db.q_one(
        "SELECT status, result, baseline_interval, due_at FROM review_task "
        "WHERE user_id = :user_id AND id = :rid",
        {"rid": nxt["review_task_id"]},
    )
    assert next_row["status"] == "pending" and next_row["result"] is None
    assert next_row["baseline_interval"] == "1d"  # 12h 序列后移一位
    # kept 边落库：lp → 已掌握，mastery 写入
    lp_row = await db.q_one(
        "SELECT status, mastery FROM learning_point WHERE user_id = :user_id AND id = :lp",
        {"lp": lp},
    )
    assert lp_row["status"] == "已掌握" and lp_row["mastery"] == pytest.approx(0.8)
    # 验收斯特 exp+=2（exp_per_keep；review_keep_20 阈值 20 未达）
    ach = await db.q_one(
        "SELECT exp, badges FROM achievement WHERE user_id = :user_id AND deleted_at IS NULL", {}
    )
    assert ach is not None and float(ach["exp"]) == pytest.approx(2.0)
    assert json.loads(ach["badges"]) == []


# --------------------------------------------------------------------------- #
# 验收 2：decayed 自环 + 更密集 + mastery 下调
# --------------------------------------------------------------------------- #


async def test_decayed_dense_next_and_mastery_down(db_conn):
    lp = await make_lp("需复习")
    lp_mastery = await db.q_one(
        "SELECT mastery FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert lp_mastery["mastery"] == 0  # 未学过默认 0
    tid = await _mk_task(lp, interval="7d")
    set_transport(RetuneTransport([{"result": "decayed", "ai_adjust": 1.5, "mastery": 0.35}]))
    out = await review_complete.complete_review(tid, "只记得一半")
    assert out["result"] == "decayed" and out["lp_status"] == "需复习"
    assert out["mastery"] == pytest.approx(0.35)
    task = await _task_row(tid)
    assert task["status"] == "done" and task["result"] == "decayed"
    next_row = await db.q_one(
        "SELECT baseline_interval, due_at FROM review_task WHERE user_id = :user_id AND id = :rid",
        {"rid": out["next"]["review_task_id"]},
    )
    assert next_row["baseline_interval"] == "4d"  # 前一档
    due = datetime.strptime(next_row["due_at"], _ISO).replace(tzinfo=timezone.utc)
    expect = 4 * 86400 * 1.5
    assert abs((due - datetime.now(timezone.utc)).total_seconds() - expect) < 3
    # mastery 下调落 lp（0 → 0.35）
    lp_row = await db.q_one(
        "SELECT status, mastery FROM learning_point WHERE user_id = :user_id AND id = :lp",
        {"lp": lp},
    )
    assert lp_row["status"] == "需复习" and lp_row["mastery"] == pytest.approx(0.35)
    # decayed 不发 exp（仅 kept 源 +2）
    ach = await db.q_one(
        "SELECT id FROM achievement WHERE user_id = :user_id AND deleted_at IS NULL", {}
    )
    assert ach is None


async def test_decayed_from_five_minutes_floors(db_conn):
    """decayed 最少 '5m'（额外档位回退不可低于基线首档）。"""
    lp = await make_lp("需复习")
    tid = await _mk_task(lp, interval="5m")
    set_transport(RetuneTransport([{"result": "decayed", "ai_adjust": 0.6, "mastery": 0.1}]))
    out = await review_complete.complete_review(tid)
    next_row = await db.q_one(
        "SELECT baseline_interval, due_at FROM review_task WHERE user_id = :user_id AND id = :rid",
        {"rid": out["next"]["review_task_id"]},
    )
    assert next_row["baseline_interval"] == "5m"
    due = datetime.strptime(next_row["due_at"], _ISO).replace(tzinfo=timezone.utc)
    assert abs((due - datetime.now(timezone.utc)).total_seconds() - 180) < 3


# --------------------------------------------------------------------------- #
# 验收 3：clamp（AI 只输出系数不越域）
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("raw,clamped", [(3.0, 2.0), (0.3, 0.5)])
async def test_adjust_clamped(db_conn, raw, clamped):
    lp = await make_lp("需复习")
    tid = await _mk_task(lp, interval="5m")
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": raw, "mastery": 0.9}]))
    out = await review_complete.complete_review(tid)
    assert out["mastery"] == pytest.approx(0.9)
    task = await _task_row(tid)
    assert task["ai_adjust"] == pytest.approx(clamped)


async def test_mastery_clamped(db_conn):
    lp = await make_lp("需复习")
    tid = await _mk_task(lp, interval="2d")
    set_transport(RetuneTransport([{"result": "decayed", "ai_adjust": 1.0, "mastery": 1.7}]))
    out = await review_complete.complete_review(tid)
    assert out["mastery"] == pytest.approx(1.0)
    lp_row = await db.q_one(
        "SELECT mastery FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert lp_row["mastery"] == pytest.approx(1.0)


# --------------------------------------------------------------------------- #
# 验收 4：AI 挂 → #21 且任务保持 pending（可重试）
# --------------------------------------------------------------------------- #


class _DeadTransport:
    async def complete(self, *a, **k):
        from app.ai_core.schemas import LLMUnavailable

        raise LLMUnavailable("挂了")

    async def stream(self, *a, **k):
        raise AssertionError("不应用流式")


async def test_ai_down_21_task_stays_pending_retryable(db_conn):
    lp = await make_lp("需复习")
    tid = await _mk_task(lp, interval="5m")
    set_transport(_DeadTransport())
    with pytest.raises(AppError) as ei:
        await review_complete.complete_review(tid)
    assert ei.value.code == ErrorCode.AI_UNAVAILABLE
    task = await _task_row(tid)
    assert task["status"] == "pending" and task["result"] is None  # 未 complete、可重试
    # 换通替身后重试成功（同一任务）
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": 1.0, "mastery": 0.5}]))
    reset_circuit()
    out = await review_complete.complete_review(tid)
    assert out["result"] == "kept"
    task = await _task_row(tid)
    assert task["status"] == "done"


# --------------------------------------------------------------------------- #
# 验收 5：重复/不存在/completion 校验
# --------------------------------------------------------------------------- #


async def test_repeated_complete_409_33(db_conn):
    lp = await make_lp("需复习")
    tid = await _mk_task(lp, interval="5m")
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": 1.0, "mastery": 0.5}]))
    await review_complete.complete_review(tid)
    with pytest.raises(AppError) as ei:
        await review_complete.complete_review(tid)
    assert ei.value.code == ErrorCode.REVIEW_TASK_ALREADY_DONE


async def test_unknown_task_404_32(db_conn):
    with pytest.raises(AppError) as ei:
        await review_complete.complete_review(99999)
    assert ei.value.code == ErrorCode.REVIEW_TASK_NOT_FOUND


def test_self_report_over_500_rejected():
    """契约体 self_report str(0..500)：超长由 schema 管网拒绝（422 #1 前置于 AI 调用）。"""
    from pydantic import ValidationError

    from app.modules.review.router import ReviewCompleteBody

    with pytest.raises(ValidationError) as ve:
        ReviewCompleteBody(self_report="x" * 501)
    err = ve.value.errors()[0]
    assert err["type"] == "string_too_long"
    assert err["loc"][-1] == "self_report"


async def test_no_self_report_defaults_empty(db_conn):
    lp = await make_lp("需复习")
    tid = await _mk_task(lp, interval="30m")
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": 1.0, "mastery": 0.6}]))
    out = await review_complete.complete_review(tid, None)
    assert out["result"] == "kept"


# --------------------------------------------------------------------------- #
# POST /reviews/{id}/complete 端点面（契约 §8 route + HTTP 码）
# --------------------------------------------------------------------------- #


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t073.db")
    with TestClient(main_mod.app) as c:
        yield c


def _seed_via_portal(client: TestClient) -> int:
    async def build() -> int:
        lp = await make_lp("需复习")
        row = await db.q_one(
            "INSERT INTO review_task (user_id, lp_id, due_at, baseline_interval, ai_adjust, "
            "status, result, created_at) VALUES (:user_id, :lp, :due, '5m', 1.0, 'pending', NULL, :now) "
            "RETURNING id",
            {
                "lp": lp,
                "due": (datetime.now(timezone.utc) - timedelta(seconds=60)).strftime(_ISO),
                "now": NOW,
            },
        )
        return int(row["id"])

    return client.portal.call(build)


def test_endpoint_complete_200_shape(client: TestClient):
    rid = _seed_via_portal(client)
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": 1.0, "mastery": 0.7}]))
    r = client.post(f"/api/v1/reviews/{rid}/complete", json={"self_report": "记得牢"})
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"review_task_id", "result", "mastery", "lp_status", "next"}
    assert body["result"] == "kept"
    assert set(body["next"].keys()) == {"review_task_id", "due_at"}


def test_endpoint_404_409_422(client: TestClient):
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": 1.0, "mastery": 0.5}]))
    r = client.post("/api/v1/reviews/99999/complete", json={})
    assert r.status_code == 404 and r.json()["code"] == "REVIEW_TASK_NOT_FOUND"
    rid = _seed_via_portal(client)
    r = client.post(f"/api/v1/reviews/{rid}/complete", json={})
    assert r.status_code == 200
    r = client.post(f"/api/v1/reviews/{rid}/complete", json={})
    assert r.status_code == 409 and r.json()["code"] == "REVIEW_TASK_ALREADY_DONE"
    r = client.post(f"/api/v1/reviews/{rid}/complete", json={"self_report": "x" * 501})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
