"""T-073 v2 检验式复习结转单测（2026-12-04 改造）。

映射表（任务→用例落点）：
- 验收 1 kept：检验 mastered → settle_from_check → result=kept、review_task done+
  ai_adjust 落列、next=档位后移 pending 新任务、mastery 落 lp、exp+=2。
- 验收 2 decayed：not_mastered → decayed（mastery 下调、next=前一档更密集、无 exp）。
- 验收 3 clamp：ai_adjust 3→2.0 / 0.3→0.5；mastery 1.7→1.0（rev-clamp-tested 口径不变）。
- 验收 4 AI 挂（检验式降级 · 原口径修订）：本地结转完成（task done、ai_adjust=1.0、
  mastery=现值）——用户已完成检验，不滞留 pending。
- 验收 5：无 pending 任务钩子静默；重复结转（已 done）静默；GET /reviews/{id}
  404 #32；POST /reviews/{id}/complete 已移除 → 405。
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
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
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


async def _settle(lp_id: int, result: str) -> dict[str, Any]:
    await review_complete.settle_from_check({"check_id": 1, "lp_id": lp_id, "result": result})
    row = await db.q_one(
        "SELECT id FROM review_task WHERE user_id = :user_id AND lp_id = :lp AND status = 'done' "
        "ORDER BY id DESC LIMIT 1",
        {"lp": lp_id},
    )
    assert row is not None
    task = await _task_row(int(row["id"]))
    return {"rid": int(row["id"]), "task": task}


# --------------------------------------------------------------------------- #
# 验收 1：kept 全链（检验 mastered → 结转+迁移+next+exp）
# --------------------------------------------------------------------------- #


async def test_kept_full_chain(db_conn):
    lp = await make_lp("需复习")
    await _mk_task(lp, interval="12h")
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": 1.2, "mastery": 0.8}]))
    out = await _settle(lp, "mastered")
    task = out["task"]
    assert task["status"] == "done" and task["result"] == "kept"
    assert task["ai_adjust"] == pytest.approx(1.2)
    assert task["completed_at"] is not None
    next_row = await db.q_one(
        "SELECT status, result, baseline_interval, due_at FROM review_task "
        "WHERE user_id = :user_id AND lp_id = :lp AND status = 'pending' "
        "ORDER BY id DESC LIMIT 1",
        {"lp": lp},
    )
    assert next_row["status"] == "pending" and next_row["result"] is None
    assert next_row["baseline_interval"] == "1d"  # 12h 序列后移一位
    # kept 边落库：lp → 已掌握，mastery 写入
    lp_row = await db.q_one(
        "SELECT status, mastery FROM learning_point WHERE user_id = :user_id AND id = :lp",
        {"lp": lp},
    )
    assert lp_row["status"] == "已掌握" and lp_row["mastery"] == pytest.approx(0.8)
    # exp+=2（exp_per_keep；review_keep_20 阈值 20 未达）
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
    tid = await _mk_task(lp, interval="7d")
    set_transport(RetuneTransport([{"result": "decayed", "ai_adjust": 1.5, "mastery": 0.35}]))
    await review_complete.settle_from_check(
        {"check_id": 1, "lp_id": lp, "result": "not_mastered"}
    )
    task = await _task_row(tid)
    assert task["status"] == "done" and task["result"] == "decayed"
    next_row = await db.q_one(
        "SELECT baseline_interval, due_at FROM review_task WHERE user_id = :user_id "
        "AND lp_id = :lp AND status = 'pending' ORDER BY id DESC LIMIT 1",
        {"lp": lp},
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
    await _mk_task(lp, interval="5m")
    set_transport(RetuneTransport([{"result": "decayed", "ai_adjust": 0.6, "mastery": 0.1}]))
    await review_complete.settle_from_check(
        {"check_id": 1, "lp_id": lp, "result": "not_mastered"}
    )
    next_row = await db.q_one(
        "SELECT baseline_interval, due_at FROM review_task WHERE user_id = :user_id "
        "AND lp_id = :lp AND status = 'pending' ORDER BY id DESC LIMIT 1",
        {"lp": lp},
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
    await _mk_task(lp, interval="5m")
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": raw, "mastery": 0.9}]))
    await review_complete.settle_from_check({"check_id": 1, "lp_id": lp, "result": "mastered"})
    task = await db.q_one(
        "SELECT ai_adjust FROM review_task WHERE user_id = :user_id AND lp_id = :lp "
        "AND status = 'done' ORDER BY id DESC LIMIT 1",
        {"lp": lp},
    )
    assert task["ai_adjust"] == pytest.approx(clamped)


async def test_mastery_clamped(db_conn):
    lp = await make_lp("需复习")
    await _mk_task(lp, interval="2d")
    set_transport(RetuneTransport([{"result": "decayed", "ai_adjust": 1.0, "mastery": 1.7}]))
    await review_complete.settle_from_check(
        {"check_id": 1, "lp_id": lp, "result": "not_mastered"}
    )
    lp_row = await db.q_one(
        "SELECT mastery FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert lp_row["mastery"] == pytest.approx(1.0)


# --------------------------------------------------------------------------- #
# 验收 4：AI 挂 → 检验式本地降级结转（不滞留 pending）
# --------------------------------------------------------------------------- #


class _DeadTransport:
    async def complete(self, *a, **k):
        from app.ai_core.schemas import LLMUnavailable

        raise LLMUnavailable("挂了")

    async def stream(self, *a, **k):
        raise AssertionError("不应用流式")


async def test_ai_down_degrades_to_local_settle(db_conn):
    """检验式降级：AI 挂 → result=检验判定、mastery=现值、ai_adjust=1.0，任务 done。"""
    lp = await make_lp("需复习")
    await _mk_task(lp, interval="5m")
    set_transport(_DeadTransport())
    reset_circuit()
    await review_complete.settle_from_check({"check_id": 1, "lp_id": lp, "result": "mastered"})
    task = await db.q_one(
        "SELECT status, result, ai_adjust FROM review_task WHERE user_id = :user_id "
        "AND lp_id = :lp AND status = 'done' ORDER BY id DESC LIMIT 1",
        {"lp": lp},
    )
    assert task["status"] == "done" and task["result"] == "kept"
    assert task["ai_adjust"] == pytest.approx(1.0)  # 本地降级：系数不微调
    lp_row = await db.q_one(
        "SELECT mastery FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert lp_row["mastery"] == pytest.approx(0)  # mastery 沿用现值（0→0）


# --------------------------------------------------------------------------- #
# 验收 5：静默面 / 读口 / 端点面
# --------------------------------------------------------------------------- #


async def test_no_pending_task_silent(db_conn):
    """无待复习任务 → 钩子静默（检验不为复习而存在）。"""
    lp = await make_lp("需复习")
    await review_complete.settle_from_check({"check_id": 1, "lp_id": lp, "result": "mastered"})
    assert await db.q_one("SELECT id FROM review_task WHERE user_id = :user_id", {}) is None


async def test_settled_task_not_settled_again(db_conn):
    """复检通过 → 原任务保持 done；下档任务被提前结转（提前检验=记忆巩固，合法演进）。"""
    lp = await make_lp("需复习")
    await _mk_task(lp, interval="5m")
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": 1.0, "mastery": 0.5}]))
    await review_complete.settle_from_check({"check_id": 1, "lp_id": lp, "result": "mastered"})
    done_count = await db.scalar(
        "SELECT COUNT(*) FROM review_task WHERE user_id = :user_id AND status = 'done'", {}
    )
    assert int(done_count) == 1
    # 复检通过 → 结转下档 pending 任务（每次检验结转最早一条）
    await review_complete.settle_from_check({"check_id": 2, "lp_id": lp, "result": "mastered"})
    done_count2 = await db.scalar(
        "SELECT COUNT(*) FROM review_task WHERE user_id = :user_id AND status = 'done'", {}
    )
    assert int(done_count2) == 2
    # 且 lp 保持已掌握（幂等迁移不触发 #29）
    lp_row = await db.q_one(
        "SELECT status FROM learning_point WHERE user_id = :user_id AND id = :lp", {"lp": lp}
    )
    assert lp_row["status"] == "已掌握"


async def test_concurrent_settle_silent_33(db_conn):
    """#33 并发窗口：settle_review 复跑已 done 的原任务 → 抛 #33；钩子层静默。"""
    lp = await make_lp("需复习")
    tid = await _mk_task(lp, interval="5m")
    set_transport(RetuneTransport([{"result": "kept", "ai_adjust": 1.0, "mastery": 0.5}]))
    await review_complete.settle_from_check({"check_id": 1, "lp_id": lp, "result": "mastered"})
    done_count = await db.scalar(
        "SELECT COUNT(*) FROM review_task WHERE user_id = :user_id AND status = 'done'", {}
    )
    assert int(done_count) == 1
    # 复检 → 下档结转（合法）；done=2
    await review_complete.settle_from_check({"check_id": 2, "lp_id": lp, "result": "mastered"})
    done_count2 = await db.scalar(
        "SELECT COUNT(*) FROM review_task WHERE user_id = :user_id AND status = 'done'", {}
    )
    assert int(done_count2) == 2
    # settle_review 层复跑**原任务**全行 → tx 闸 rowcount=0 → #33（抛出点保留）
    orig = await db.q_one(
        review_complete._TASK_SELECT + "WHERE t.id = :rid AND t.user_id = :user_id",
        {"rid": tid},
    )
    assert orig is not None
    with pytest.raises(AppError) as ei:
        await review_complete.settle_review(dict(orig), "mastered")
    assert ei.value.code == ErrorCode.REVIEW_TASK_ALREADY_DONE


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t073.db")
    with TestClient(main_mod.app) as c:
        yield c


def test_endpoint_get_review_404_32(client: TestClient):
    r = client.get("/api/v1/reviews/99999")
    assert r.status_code == 404 and r.json()["code"] == "REVIEW_TASK_NOT_FOUND"


def test_endpoint_get_review_200_shape(client: TestClient):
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

    rid = client.portal.call(build)
    r = client.get(f"/api/v1/reviews/{rid}")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"id", "lp_id", "due_at", "status", "result"}
    assert body["status"] == "pending"


def test_endpoint_self_report_complete_removed(client: TestClient):
    """自述完成端点已移除（检验式改造）：POST /reviews/{id}/complete → 405。"""
    r = client.post("/api/v1/reviews/1/complete", json={"self_report": "x"})
    assert r.status_code == 405
