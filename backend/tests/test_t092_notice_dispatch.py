"""T-092 督学提醒派发 job 单测（09-notifications-domain.md T-092）。

映射表（任务 → 用例落点）：
- rule 1 每分钟 tick 自续：handle 后产生下一期 pending 行（next_run_at≈now+1min）；
  worker.TASKS 注册面；ensure_schedule 幂等（in-flight 不重复）+ 重启恢复
  （最近一期 last_run=今日 → 携 sent_windows 续排；跨日 → 全新状态）。
- rule 2a review 即时条：钩子行计入当日上限口径（本文件用任意 channel 行注记计数）。
- rule 2b 督学窗口：10:00/20:00 进窗 fire 一次（晚到窗口恢复补发）；当日学习
  分钟>0 → 不发但窗口仍标记（幂等）；分钟=0 → 站内 inapp 行落库。
- rule 2c 当日行数≥4 → 本日停止（窗口仍标记、明日重置）；行数口径=notification
  表当日全部行（channel 无关——到期钩子行/降级行一并计入）。
- rule 3 push 辅路：push_enabled='1' + 有效订阅 → 当日 inapp unread 推送成功
  转 pushed；开关关断 → 0 发送静默（行保 unread）；410 → 订阅禁用不重试并
  吞码；一般终败（#38）→ 日志吞码降级站内（tick 不失败、自续不止）。
- rule 4 payload 幂等：{"last_run","sent_windows"} 每 tick 持久化；跨日重置
  （last_run≠today → sent_windows 清空重发）。

时区口径：D3 日口径=Asia/Shanghai；测试以 _now_cst seam 冻结钟（不依赖挂钟窗口），
seed 行 created_at 由冻结点推导保证落在冻结日的 [start,end) 内。冻结点取「运行日
当日」（BUG-007 方案 B，沿 test_notifications.py 先例）——tick 内 notify 新行落真挂
钟、与冻结点恒同日，当日扫窗恒罩住挂钟行，跨日确定性。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import pytest

import app.jobs.tasks.notice_dispatch as ND
from app.core import db
from app.core import webpush as W
from app.core.webpush import PushSendError
from app.jobs import queue
from app.jobs.types import JobType
from tests.conftest import NOW

_CST = ZoneInfo("Asia/Shanghai")


def _cst(h: int, mi: int = 0, *, day=None) -> datetime:
    """冻结点=「运行日当日」指定时刻（CST）；day 供跨日/异日重置用例显式覆盖。

    BUG-007 方案 B：督学新行由 notify 落真挂钟，与运行日恒同日 → 当日扫窗恒罩住。
    """
    if day is None:
        base = datetime.now(_CST)
    else:
        base = datetime.combine(day, datetime.min.time(), tzinfo=_CST)
    return base.replace(hour=h, minute=mi, second=0, microsecond=0)


def _freeze(monkeypatch: pytest.MonkeyPatch, dt: datetime) -> None:
    monkeypatch.setattr(ND, "_now_cst", lambda: dt)


def _seed_ts(dt: datetime) -> str:
    """冻结点前一分钟的 UTC ISO——保证 seed 行落在冻结 CST 日窗口内。"""
    return (dt - timedelta(minutes=1)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _seed_notification(dt: datetime, *, channel: str = "inapp", status: str = "unread") -> None:
    await db.admin_execute(
        "INSERT INTO notification (user_id, channel, title, body, status, created_at) "
        "VALUES (1, ?, ?, ?, ?, ?)",
        (channel, "已到复习时间了《t》", "花两分钟温一下", status, _seed_ts(dt)),
    )


async def _seed_minutes(dt: datetime, minutes: int) -> None:
    await db.admin_execute(
        "INSERT INTO learning_record (user_id, period_type, period_value, study_minutes, created_at) "
        "VALUES (1, 'day', ?, ?, ?)",
        (dt.strftime("%Y-%m-%d"), minutes, NOW),
    )


async def _set_push(enabled: bool) -> None:
    await db.admin_execute(
        "INSERT OR REPLACE INTO user_setting (user_id, key, value, created_at) "
        "VALUES (1, 'push_enabled', ?, ?)",
        ("1" if enabled else "0", NOW),
    )


async def _notifs() -> list[dict]:
    return await db.admin_q("SELECT id, channel, status, title FROM notification ORDER BY id")


async def _tick(payload: Any = None) -> dict[str, Any]:
    """驱动一期 handle（含前行 enqueue + 状态推进），返回下一期 payload（dict）。"""
    job_id = await queue.enqueue(JobType.NOTICE_DISPATCH.value, payload)
    await ND.handle_notice_dispatch(job_id, payload)
    row = await db.admin_q(
        "SELECT payload FROM job_task WHERE type = :jt ORDER BY id DESC LIMIT 1",
        (JobType.NOTICE_DISPATCH.value,),
    )
    return json.loads(row[0]["payload"]) if row[0]["payload"] else {}


@pytest.fixture(autouse=True)
async def _sender_seam():
    """每用例后必回真发送 seam（防泄漏至其他测试文件；push leg 用例显式注入）。"""
    yield
    W.set_push_sender(None)


class LockedSender:
    """可编排替身：plan[i]=异常则第 i 次调用抛出，None=成功。"""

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
# rule 2b：督学窗口（0 分钟 fire once / 分钟>0 抑制 / 晚到恢复）
# --------------------------------------------------------------------------- #
async def test_first_window_fires_and_marks_state(db_conn, monkeypatch):  # noqa: ARG001
    dt = _cst(10, 5)
    _freeze(monkeypatch, dt)
    state = await _tick()  # payload=None：每日首跑
    rows = await _notifs()
    assert len(rows) == 1
    assert rows[0]["channel"] == "inapp" and rows[0]["status"] == "unread"
    assert rows[0]["title"] == "今天还没学习"
    assert state == {"last_run": dt.strftime("%Y-%m-%d"), "sent_windows": ["10:00"]}
    # 二次 tick（携 state）：同日同窗口不重发
    state2 = await _tick(state)
    assert len(await _notifs()) == 1
    assert state2["sent_windows"] == ["10:00"]


async def test_positive_minutes_suppresses_but_marks_window(db_conn, monkeypatch):  # noqa: ARG001
    dt = _cst(10, 5)
    _freeze(monkeypatch, dt)
    await _seed_minutes(dt, 25)  # 当日已有学习记录
    state = await _tick()
    assert len(await _notifs()) == 0  # 分钟>0 → 不发（rule 2b）
    # 窗口仍标记：同日再次 tick（哪怕分钟记录消失）也不补发本窗
    state2 = await _tick(state)
    assert len(await _notifs()) == 0
    assert state2["sent_windows"] == ["10:00"]


async def test_late_restart_recovers_missed_windows_once(db_conn, monkeypatch):  # noqa: ARG001
    """重启晚到窗口（payload 为空）：已越窗逐窗恢复 fire 一次——10:00 晚补 + 20:00。"""
    dt = _cst(20, 5)
    _freeze(monkeypatch, dt)
    state = await _tick()
    rows = await _notifs()
    assert len(rows) == 2  # 两窗各 1 条（同一 tick 内连发）
    assert state == {"last_run": dt.strftime("%Y-%m-%d"), "sent_windows": ["10:00", "20:00"]}


async def test_second_window_fires_after_first_consumed(db_conn, monkeypatch):  # noqa: ARG001
    dt = _cst(10, 5)
    _freeze(monkeypatch, dt)
    state = await _tick()  # 10:00 窗
    _freeze(monkeypatch, _cst(20, 5))
    state2 = await _tick(state)  # 同日续跑 → 20:00 窗
    rows = await _notifs()
    assert len(rows) == 2
    assert state2 == {"last_run": dt.strftime("%Y-%m-%d"), "sent_windows": ["10:00", "20:00"]}


# --------------------------------------------------------------------------- #
# rule 2c：当日上限（≥4 停止；口径=当日全部 notification 行）
# --------------------------------------------------------------------------- #
async def test_daily_cap_stops_at_four(db_conn, monkeypatch):  # noqa: ARG001
    dt = _cst(10, 5)
    _freeze(monkeypatch, dt)
    for _ in range(3):
        await _seed_notification(dt)  # 已有 3 条（如钩子行）
    state = await _tick()
    rows = await _notifs()
    assert len(rows) == 4  # 3+1：第 4 条补满
    assert state["sent_windows"] == ["10:00"]
    state2 = await _tick(state)
    assert len(await _notifs()) == 4  # 已达上限 → 窗口标记、不再发
    assert state2["sent_windows"] == ["10:00"]


async def test_cap_counts_non_inapp_rows_too(db_conn, monkeypatch):  # noqa: ARG001
    """口径=当日全部行（channel 无关）：4 条 webpush 行 → 督学窗口直接闸住。"""
    dt = _cst(20, 5)
    _freeze(monkeypatch, dt)
    for _ in range(4):
        await _seed_notification(dt, channel="webpush")
    state = await _tick()
    rows = await _notifs()
    assert len(rows) == 4
    assert rows[0]["channel"] == "webpush"
    assert state["sent_windows"] == ["10:00", "20:00"]  # 窗口仍标记


# --------------------------------------------------------------------------- #
# rule 3：push 辅路
# --------------------------------------------------------------------------- #
async def test_push_leg_sends_and_marks_pushed(db_conn, monkeypatch):  # noqa: ARG001
    dt = _cst(10, 5)
    _freeze(monkeypatch, dt)
    await _set_push(True)
    from app.modules.push import service as push_service

    await push_service.subscribe("https://push.example/sub-1", {"p256dh": "P", "auth": "A"})
    fake = LockedSender()
    W.set_push_sender(fake.sender())
    await _seed_notification(dt)  # 当日 inapp unread（如复习钩子行）
    state = await _tick()
    assert len(fake.calls) == 2  # seed 行 + 本 tick 新产的督学行，均被推送
    assert json.loads(fake.calls[0]["payload"])["title"] == "已到复习时间了《t》"
    assert json.loads(fake.calls[1]["payload"])["title"] == "今天还没学习"
    assert state["sent_windows"] == ["10:00"]
    rows = await _notifs()
    assert all(r["status"] == "pushed" for r in rows)


async def test_push_disabled_skips_silently(db_conn, monkeypatch):  # noqa: ARG001
    dt = _cst(10, 5)
    _freeze(monkeypatch, dt)
    await _set_push(False)
    from app.modules.push import service as push_service

    await push_service.subscribe("https://push.example/sub-1", {"p256dh": "P", "auth": "A"})
    fake = LockedSender()
    W.set_push_sender(fake.sender())
    await _seed_notification(dt)
    await _tick()  # 不抛码
    assert len(fake.calls) == 0
    rows = await _notifs()
    assert len(rows) == 2  # 站内照落：seed 行 + 本 tick 新督学行
    assert all(r["status"] == "unread" for r in rows)  # 均不推 Push、不改站内状态


async def test_push_gone_disables_sub_and_tick_survives(db_conn, monkeypatch):  # noqa: ARG001
    dt = _cst(10, 5)
    _freeze(monkeypatch, dt)
    await _set_push(True)
    from app.modules.push import service as push_service

    await push_service.subscribe("https://push.example/gone", {"p256dh": "P", "auth": "A"})
    fake = LockedSender()
    fake.plan = [PushSendError("gone", gone=True)]
    W.set_push_sender(fake.sender())
    await _seed_notification(dt)
    state = await _tick()  # #38 在 dispatch 层被吞（降级站内已可达：inapp 行本身）
    rows = await _notifs()
    assert rows[0]["status"] == "failed"
    sub = await db.admin_q("SELECT disabled_at FROM push_subscription")
    assert sub[0]["disabled_at"] is not None  # 410 → 端点禁用、不重试
    assert state["sent_windows"] == ["10:00"]  # tick 未被 push 失败打断


async def test_push_dead_endpoint_fails_row_and_swallows_code(db_conn, monkeypatch):  # noqa: ARG001
    dt = _cst(10, 5)
    _freeze(monkeypatch, dt)
    await _set_push(True)
    from app.modules.push import service as push_service

    await push_service.subscribe("https://push.example/dead", {"p256dh": "P", "auth": "A"})
    fake = LockedSender()
    fake.plan = [PushSendError("fail", gone=False)] * 4  # 每行 2 次尝试（重试 1 次）均终败
    W.set_push_sender(fake.sender())
    await _seed_notification(dt)
    await _tick()  # 吞 #38：不外抛（ops §3：PUSH_DELIVERY_FAILED→降级站内）
    assert len(fake.calls) == 4
    rows = await _notifs()
    assert all(r["status"] == "failed" for r in rows)


# --------------------------------------------------------------------------- #
# rule 4：跨日重置 + 启动引导（ensure_schedule 幂等/恢复）
# --------------------------------------------------------------------------- #
async def test_cross_day_resets_windows(db_conn, monkeypatch):  # noqa: ARG001
    day1 = datetime.now(_CST).date()
    day2 = day1 + timedelta(days=1)
    _freeze(monkeypatch, _cst(10, 5, day=day1))
    state = await _tick()  # day1 先烧 10:00 窗
    _freeze(monkeypatch, _cst(20, 5, day=day1))
    state = await _tick(state)  # 同日 20:00 窗
    _freeze(monkeypatch, _cst(10, 5, day=day2))
    state3 = await _tick(state)  # 跨日：last_run≠today → 重置重发
    rows = await _notifs()
    assert len(rows) == 3
    assert state3 == {"last_run": day2.isoformat(), "sent_windows": ["10:00"]}


async def test_ensure_schedule_idempotent_and_recovery(db_conn, monkeypatch):  # noqa: ARG001
    first = await ND.ensure_schedule()
    rows = await db.admin_q(
        "SELECT id, status, payload FROM job_task WHERE type = :jt ORDER BY id",
        (JobType.NOTICE_DISPATCH.value,),
    )
    assert len(rows) == 1 and rows[0]["status"] == "pending"
    assert rows[0]["payload"] is None  # 无历史 → 全新状态
    again = await ND.ensure_schedule()
    assert again == first  # in-flight 不重复补期

    # 跑一期产生当日 state，全部置断 done 后重启：恢复最近当日状态（防已发窗口重发）
    dt = _cst(10, 5)
    _freeze(monkeypatch, dt)
    await ND.handle_notice_dispatch(first, None)
    await db.admin_execute(
        "UPDATE job_task SET status = 'done' WHERE type = :jt",
        (JobType.NOTICE_DISPATCH.value,),
    )
    recovered = await ND.ensure_schedule()
    rows2 = await db.admin_q(
        "SELECT payload FROM job_task WHERE type = :jt AND id = :jid",
        (JobType.NOTICE_DISPATCH.value, recovered),
    )
    assert json.loads(rows2[0]["payload"]) == {
        "last_run": dt.strftime("%Y-%m-%d"),
        "sent_windows": ["10:00"],
    }

    # 最近一期是异日 state → 不恢复（跨日 = 全新起跑）
    await db.admin_execute(
        "UPDATE job_task SET status = 'done', payload = :p WHERE type = :jt",
        (json.dumps({"last_run": "2021-01-01", "sent_windows": ["10:00"]}),
         JobType.NOTICE_DISPATCH.value),
    )
    fresh = await ND.ensure_schedule()
    rows3 = await db.admin_q(
        "SELECT payload FROM job_task WHERE type = :jt AND id = :jid",
        (JobType.NOTICE_DISPATCH.value, fresh),
    )
    assert rows3[0]["payload"] is None


async def test_next_run_schedules_one_minute_ahead(db_conn, monkeypatch):  # noqa: ARG001
    _freeze(monkeypatch, _cst(10, 5))
    await _tick()
    rows = await db.admin_q(
        "SELECT next_run_at, created_at FROM job_task WHERE type = :jt "
        "AND status = 'pending' ORDER BY id",
        (JobType.NOTICE_DISPATCH.value,),
    )
    assert len(rows) == 2  # 触发行（未被 claim，仍 pending）+ 自续下一期
    created = datetime.strptime(rows[-1]["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    nxt = datetime.strptime(rows[-1]["next_run_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    assert 55 <= (nxt - created).total_seconds() <= 62
    assert rows[-1]["next_run_at"] > rows[0]["next_run_at"]  # 自续行真为"下一期"


def test_worker_registration():
    from app.jobs import worker

    assert worker.TASKS.get(JobType.NOTICE_DISPATCH.value) is ND.handle_notice_dispatch
