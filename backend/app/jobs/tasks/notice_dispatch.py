"""jobs/tasks/notice_dispatch（T-092）：督学提醒派发 job（ops §3，每分钟 tick 自续）。

规则（ops §2 D3 冻结）：
- rule 1：每分钟 tick（自续 enqueue_scheduled_next，NOTICE_DISPATCH_INTERVAL_MIN=1）；
  启动引导 ensure_schedule()（lifespan）无 in-flight 才补一期；重启恢复：最近一期
  payload.last_run=今日 → 携同一 sent_windows 续排，已发窗口不重发（rule 4 幂等）。
- rule 2a：到期复习即时 1 条——由 on_review_due 钩子（T-072 dispatch）触达，
  本 job 不等窗口、不重复发；钩子通知计入当日行数（rule 2c 上限口径=当日全部行）。
- rule 2b：每日督学——仅当「当日学习分钟=0」（learning_record day 行 SUM(study_minutes)，
  上海时区日口径）时 10:00 与 20:00 各 1 条；缺失非 09:00/18:00 streak 档（B 修正）。
  窗口判定规则：进窗即记 sent_windows（无论是否触发——幂等，当日不再补发该窗）；
  晚到窗口（重启后已越窗）按「进窗恢复」逐窗 fire 一次。
- rule 2c：当日计数=notification 表当日行数（channel 无关、deleted_at IS NULL），
  ≥NOTIFY_DAILY_TOTAL_MAX(4) → 本日停止（窗口仍标记）。
- rule 3：push_enabled 非 '1' → 不推 Push 静默跳过（无码，PUSH_DISABLED 已删 B20）；
  站内 inapp 行照落。push 辅路：每 tick 扫当日 channel='inapp' AND status='unread' 行
  → push_send()（内部：开关门/订阅门/幂等闸/410 禁用/重试——见 core/webpush）；
  投递终败 AppError #38 → 日志吞码（ops §3「PUSH_DELIVERY_FAILED→降级站内」——
  inapp 行本身即降级形态，tick 不计失败、不回退退避）。
- rule 4：state=job payload {"last_run":"上海日","sent_windows":[...]}——每 tick 末
  持久化回本行 + 携带进下一期（跨日重置）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.config import constants as C
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.logging import log_event
from app.core.notify import notify
from app.core.webpush import push_send
from app.jobs import queue
from app.jobs.types import JobType

_ISO = "%Y-%m-%dT%H:%M:%SZ"
_CST = ZoneInfo("Asia/Shanghai")  # D3 日口径=上海时区（learning_record period_value 同源）

_SUPERVISE_TITLE = "今天还没学习"
_SUPERVISE_BODY = "先学 10 分钟吧——从计划页接一个小点开始"

_PUSH_SCAN_LIMIT = 20  # 单 tick push 辅路扫描上限（每人每分钟在途通知量级远小于此）

_PENDING_SELF_SQL = (
    "SELECT id FROM job_task WHERE user_id = :user_id AND type = :jt "
    "AND status IN ('pending','running')"
)


def _now_cst() -> datetime:
    """测试 seam：跨日/窗口判定统一挂此处（tzdata 已装；上海时区 D3 口径）。"""
    return datetime.now(_CST)


def _day_bounds(day: str) -> tuple[str, str]:
    """上海日 YYYY-MM-DD → 当日 UTC 边界 [start, end) ISO（与 created_at 比对）。"""
    local_start = datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=_CST)
    start = local_start.astimezone(timezone.utc)
    end = (local_start + timedelta(days=1)).astimezone(timezone.utc)
    return start.strftime(_ISO), end.strftime(_ISO)


async def ensure_schedule() -> int:
    """启动引导：无 in-flight 才补一期；重启恢复最近一期的当日状态（防窗口重发）。"""
    en_route = await db.q_one(_PENDING_SELF_SQL, {"jt": JobType.NOTICE_DISPATCH.value})
    if en_route is not None:
        return int(en_route["id"])
    seed: object = None
    today = _now_cst().strftime("%Y-%m-%d")
    latest = await db.q_one(
        "SELECT payload FROM job_task WHERE user_id = :user_id AND type = :jt "
        "ORDER BY id DESC LIMIT 1",
        {"jt": JobType.NOTICE_DISPATCH.value},
    )
    if latest is not None and latest["payload"]:
        try:
            state = json.loads(latest["payload"])
        except ValueError:
            state = None
        if isinstance(state, dict) and state.get("last_run") == today:
            seed = {"last_run": today, "sent_windows": list(state.get("sent_windows") or [])}
    return await queue.enqueue_scheduled_next(
        JobType.NOTICE_DISPATCH.value, C.NOTICE_DISPATCH_INTERVAL_MIN, seed
    )


async def handle_notice_dispatch(job_id: int, payload: Any) -> None:
    """每分钟 tick：督学窗口（D3 频率）+ push 辅路 + 状态持久化 + 自续。"""
    now = _now_cst()
    today = now.strftime("%Y-%m-%d")
    hhmm = now.strftime("%H:%M")
    state: dict[str, Any] = payload if isinstance(payload, dict) else {}
    last_run = state.get("last_run")
    sent_windows = list(state.get("sent_windows") or [])
    if last_run != today:
        # rule 4：每日首跑/跨日重置（幂等防重复窗口）
        last_run = today
        sent_windows = []
    start_utc, end_utc = _day_bounds(today)

    # ---- rule 2b/2c：每日督学窗口（10:00 / 20:00，仅 0 分钟、≤4 上限）----
    for window in C.NOTIFY_SUPERVISE_TIMES:
        if window in sent_windows or hhmm < window:
            continue  # 已发过 / 未到点（晚到窗口按进窗恢复补发一次）
        sent_windows.append(window)  # 进窗即记：当日不再补发该窗（无论触发与否）
        todays_rows = await db.scalar(
            "SELECT COUNT(*) FROM notification "
            "WHERE user_id = :user_id AND created_at >= :start AND created_at < :end "
            "AND deleted_at IS NULL",
            {"start": start_utc, "end": end_utc},
        )
        if todays_rows >= C.NOTIFY_DAILY_TOTAL_MAX:
            continue  # rule 2c：本日停止（窗口仍标记，明天重置）
        minutes = await db.scalar(
            "SELECT COALESCE(SUM(study_minutes), 0) FROM learning_record "
            "WHERE user_id = :user_id AND period_type = 'day' "
            "AND period_value = :day AND deleted_at IS NULL",
            {"day": today},
        )
        if minutes != 0:
            continue  # rule 2b：当日已学习（分钟>0）→ 本窗不发
        await notify("inapp", _SUPERVISE_TITLE, _SUPERVISE_BODY, None)

    # ---- rule 3：push 辅路（当日 inapp 未读 → push_send；开关关/未订阅由内部门静默）----
    todays_unread = await db.q(
        "SELECT id FROM notification "
        "WHERE user_id = :user_id AND channel = 'inapp' AND status = 'unread' "
        "AND created_at >= :start AND created_at < :end AND deleted_at IS NULL "
        "ORDER BY id LIMIT :lim",
        {"start": start_utc, "end": end_utc, "lim": _PUSH_SCAN_LIMIT},
    )
    for row in todays_unread:
        try:
            await push_send(int(row["id"]))
        except AppError as exc:
            if exc.code is not ErrorCode.PUSH_DELIVERY_FAILED:
                raise
            # ops §3：PUSH_DELIVERY_FAILED→降级站内（inapp 行可达）；log 后吞码不失败 tick
            log_event("error", ErrorCode.PUSH_DELIVERY_FAILED.name,
                      "push_send 终败，已降级站内（notice_dispatch tick 吞码）")

    # ---- rule 4：状态持久 + 自续（下一期携带同一 state；跨日由 next tick 重置）----
    next_state = {"last_run": today, "sent_windows": sent_windows}
    await db.execute(
        "UPDATE job_task SET payload = :p WHERE id = :jid AND user_id = :user_id",
        {"p": json.dumps(next_state, ensure_ascii=False), "jid": job_id},
    )
    await queue.enqueue_scheduled_next(
        JobType.NOTICE_DISPATCH.value, C.NOTICE_DISPATCH_INTERVAL_MIN, next_state
    )


# 模块导入期注册（main.py 导入即 register 约定，同 review_dispatch）。
from app.jobs import worker  # noqa: E402

worker.register(JobType.NOTICE_DISPATCH.value, handle_notice_dispatch)
