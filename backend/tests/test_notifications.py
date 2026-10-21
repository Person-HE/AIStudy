"""T-094 通知域 AC 面·站内（test_notifications.py，任务件命名）。

命名偏差登记（T-087 先例）：任务件技术动作命名为 test_notifications.py/test_push.py，
仓库既有口径 test_t09x_*——按任务件命名落位；本文件承接 AC-012-1 判定与 D3 频率集成面。

映射表（AC/规则 → 用例落点）：
- AC-012-1 到点提醒可见（站内）：review_due 钩子提醒 → GET /notifications 可见
  （unread_count/items 契约字段）→ 用户点读（POST read 204）→ unread→read 迁移。
- AC-012-1 督学窗口提醒可见：notice_dispatch 10:00 窗行 → 用户 API 列表可见。
- D3 频率上限跨窗口计数（rule 2a 钩子即时条计入当日预算 + rule 2c 跨窗累计）：
  10:00/20:00 两窗各 1 条且钩子行一并计入预算；≥4 → 本日停止（督学不再产行，
  钩子即时条按 rule 2a 不受 D3 闸）；GET unread_count 与表行数对数一致。
- push_enabled 开→关旅程：关断后 0 新 push（AC-012-2）且站内行照落可见。
- 判分口径：全链无 PUSH_DISABLED 码（B20 删除，AC-012-2 静默面在 test_push.py）。

时区口径：冻结钟取「运行日当日」10:05/20:05（CST）——钩子行 created_at 显式盖戳入窗，
督学行由 notify 落真时（同日恒在窗内），消挂钟日期漂移。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
import app.jobs.tasks.notice_dispatch as ND
from app.core import db, hooks, notify as notify_mod
from app.core import webpush as W
from app.jobs import queue
from app.jobs.types import JobType

_DISPATCH = JobType.NOTICE_DISPATCH.value
_CST = ZoneInfo("Asia/Shanghai")


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t094-notif.db")
    with TestClient(main_mod.app) as c:
        yield c


def _cst_at(hour: int, minute: int) -> datetime:
    now_local = datetime.now(_CST)
    return now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)


def _stamp_hook_row(client: TestClient, nid: int, dt: datetime) -> None:
    created = (dt - timedelta(minutes=10)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    client.portal.call(
        db.admin_execute, "UPDATE notification SET created_at=? WHERE id=?", (created, nid)
    )


def _tick(client: TestClient, payload: Any) -> dict[str, Any]:
    """驱动一期 dispatch tick（app 循环内 enqueue+handle），返回自续行的下一期 state。"""
    job_id = client.portal.call(queue.enqueue, _DISPATCH, payload)
    client.portal.call(ND.handle_notice_dispatch, job_id, payload)
    row = client.portal.call(
        db.q_one,
        "SELECT payload FROM job_task "
        "WHERE user_id = :user_id AND type = :jt ORDER BY id DESC LIMIT 1",
        {"jt": _DISPATCH},
    )
    return json.loads(row["payload"]) if row and row["payload"] else {}


def _state_of(client: TestClient) -> dict[str, Any]:
    row = client.portal.call(
        db.q_one,
        "SELECT payload FROM job_task "
        "WHERE user_id = :user_id AND type = :jt ORDER BY id DESC LIMIT 1",
        {"jt": _DISPATCH},
    )
    return json.loads(row["payload"]) if row and row["payload"] else {}


def _hook(client: TestClient, ref_id: int, *, title: str = "到复习时间了",
          dt: datetime | None = None) -> int:
    nid = client.portal.call(
        notify_mod.notify, "inapp", title, "温一下", {"type": "review", "id": ref_id}
    )
    if dt is not None:
        _stamp_hook_row(client, nid, dt)
    return nid


class FakeTransport:
    """push leg 替身；plan[i] 非空则第 i 次调用抛出。"""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.plan: list[Exception | None] = []

    def sender(self):
        plan, calls = self.plan, self.calls

        async def _call(info: dict[str, Any], payload: str) -> None:
            calls.append({"info": dict(info), "payload": payload})
            idx = len(calls) - 1
            if idx < len(plan) and plan[idx] is not None:
                raise plan[idx]

        return _call


# --------------------------------------------------------------------------- #
# AC-012-1：到点提醒可见（站内旅程）
# --------------------------------------------------------------------------- #
def test_ac012_1_review_reminder_visible_then_read(client: TestClient):  # noqa: ARG001
    client.portal.call(
        hooks.emit_review_due, {"lp_id": 11, "title": "位运算", "review_task_id": 33}
    )
    out = client.get("/api/v1/notifications?status=unread").json()
    assert out["unread_count"] == 1
    item = out["items"][0]
    assert item["title"] == "到复习时间了"
    assert item["channel"] == "inapp" and item["status"] == "unread"
    assert item["biz_ref"] == {"type": "review", "id": 33}
    nid = item["notification_id"]
    res = client.post(f"/api/v1/notifications/{nid}/read")
    assert res.status_code == 204
    unread = client.get("/api/v1/notifications?status=unread").json()
    assert unread["unread_count"] == 0 and unread["items"] == []
    read = client.get("/api/v1/notifications?status=read").json()
    assert [i["notification_id"] for i in read["items"]] == [nid]
    assert read["unread_count"] == 0


def test_ac012_1_supervise_window_reminder_visible(client: TestClient, monkeypatch):  # noqa: ARG001
    monkeypatch.setattr(ND, "_now_cst", lambda: _cst_at(10, 5))
    state = _tick(client, None)
    out = client.get("/api/v1/notifications?status=unread").json()
    assert out["unread_count"] == 1
    assert out["items"][0]["title"] == "今天还没学习"
    assert state["sent_windows"] == ["10:00"]


# --------------------------------------------------------------------------- #
# D3 频率上限跨窗口计数（rule 2a 钩子即时条计入预算 + rule 2c 跨窗累计/闸停）
# --------------------------------------------------------------------------- #
def test_d3_hook_rows_count_into_daily_cap_across_windows(
    client: TestClient, monkeypatch
):  # noqa: ARG001
    monkeypatch.setattr(ND, "_now_cst", lambda: _cst_at(10, 5))
    froze = _cst_at(10, 5)
    for ref in (1, 2):
        _hook(client, ref, dt=froze)
    state = _tick(client, None)  # 10:00 窗：钩子 2 条占预算 + 督学 1 条 = 当日 3（<4 可发）
    out = client.get("/api/v1/notifications?status=all").json()
    assert out["unread_count"] == 3

    monkeypatch.setattr(ND, "_now_cst", lambda: _cst_at(20, 5))
    state = _tick(client, state)  # 20:00 窗 → 预算累计 3<4 → 补第 4 条（督学）
    out = client.get("/api/v1/notifications?status=all").json()
    assert out["unread_count"] == 4

    # 第 5 条=钩子即时条（rule 2a 不受 D3 闸）照常落库；督学不再产行（rule 2c）
    monkeypatch.setattr(ND, "_now_cst", lambda: _cst_at(20, 6))
    _hook(client, 3, title="第 5 条（钩子即时）")
    state = _tick(client, state)
    out = client.get("/api/v1/notifications?status=unread").json()
    assert out["unread_count"] == 5
    titles = [i["title"] for i in out["items"]]
    assert titles.count("今天还没学习") == 2  # 10:00 + 20:00 各一条
    assert state["sent_windows"] == ["10:00", "20:00"]


def test_d3_cap_suppresses_fifth_supervise_row(client: TestClient, monkeypatch):  # noqa: ARG001
    monkeypatch.setattr(ND, "_now_cst", lambda: _cst_at(10, 5))
    froze = _cst_at(10, 5)
    for i in range(4):
        _hook(client, i, dt=froze)
    state = _tick(client, None)
    out = client.get("/api/v1/notifications?status=all").json()
    assert out["unread_count"] == 4  # ≥4 → 本日停止（督学不产行）
    assert state == _state_of(client)  # 幂等：state 未变
    assert state["sent_windows"] == ["10:00"]  # 窗口仍已标记


# --------------------------------------------------------------------------- #
# push_enabled 开→关旅程：关断后 push 0 条、站内照落且可见（AC-012-2 / rule 3）
# --------------------------------------------------------------------------- #
def test_ac012_2_toggle_off_stops_push_keeps_inapp(client: TestClient, monkeypatch):  # noqa: ARG001
    monkeypatch.setattr(ND, "_now_cst", lambda: _cst_at(10, 5))
    res = client.put("/api/v1/settings/push_enabled", json={"value": "1"})
    assert res.status_code == 200
    res = client.post(
        "/api/v1/push/subscriptions",
        json={"endpoint": "https://push.example/ac", "keys": {"p256dh": "P", "auth": "A"}},
    )
    assert res.status_code == 204
    t = FakeTransport()
    W.set_push_sender(t.sender())
    _hook(client, 1, dt=_cst_at(10, 5))
    state = _tick(client, None)
    assert len(t.calls) == 2  # 开启面：钩子行 + 督学行均推送

    res = client.put("/api/v1/settings/push_enabled", json={"value": "0"})
    assert res.status_code == 200
    _hook(client, 2, title="第二条钩子", dt=_cst_at(10, 6))
    _tick(client, state)
    assert len(t.calls) == 2  # 关断面：0 新 push（AC-012-2）
    rows = client.portal.call(
        db.admin_q, "SELECT id,status FROM notification ORDER BY id"
    )
    assert [(r["id"], r["status"]) for r in rows] == [
        (1, "pushed"), (2, "pushed"), (3, "unread")
    ]
    out = client.get("/api/v1/notifications?status=unread").json()
    # T-091 未读口径：未点读（unread/pushed 均算）；列表按 created_at DESC，序无关断言
    assert out["unread_count"] == 3
    assert sorted(i["status"] for i in out["items"]) == ["pushed", "pushed", "unread"]
