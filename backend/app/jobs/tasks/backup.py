"""jobs/tasks/backup（T-104）：每日 03:00±5min（上海时区）窗型自续备份 job。

- rule 3：窗型调度——ensure_schedule() 启动引导（lifespan）无 in-flight 才补一期；
  tick 判定（_decide）：同日已成功→不跑、自续=明日窗；未到今日窗→不跑、自续=今日窗
  （worker 到点自动 fire）；窗内或已错过→补跑一次（rule 1 幂等覆盖，首个可跑时机）。
  抖动=sha256(上海日) 确定性 0..BACKUP_JITTER_MAX_S（0..300s，无随机态）。
- rule 1/2：备份执行=core/backup.create_backup("daily")（同日幂等覆盖+池滚动）。
- rule 4：失败=任务体向上抛 → worker 退避 3 次（1/5/15min）→ failed+last_error
  （T-106 health 经 failed_24h 计数告警）。
- rule 4 state：payload={"last_success_date","last_backup_file","next_fire_utc"}
  每 tick 持久化携带（重启恢复=ensure 复用 state；同日成功不重跑）。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.config import constants as C
from app.core import backup as backup_core
from app.core import db
from app.jobs import queue
from app.jobs.types import JobType

_ISO = "%Y-%m-%dT%H:%M:%SZ"
_SH = ZoneInfo("Asia/Shanghai")
_BACKUP_TYPE = JobType.BACKUP.value

_PENDING_SELF_SQL = (
    "SELECT id FROM job_task WHERE user_id = :user_id AND type = :jt "
    "AND status IN ('pending','running')"
)


def _now_cst() -> datetime:
    """测试 seam：跨日/窗判定统一挂此处（同 notice_dispatch 口径）。"""
    return datetime.now(_SH)


def _jitter_seconds(day: str) -> int:
    """确定性抖动 0..BACKUP_JITTER_MAX_S：sha256(上海日) 取模（无随机态）。"""
    digest = hashlib.sha256(day.encode("utf-8")).digest()
    return digest[0] % (C.BACKUP_JITTER_MAX_S + 1)


def _fire_local(day: str) -> datetime:
    """上海日 YYYY-MM-DD → 当日 03:00+确定性抖动 的上海本地时刻。"""
    base = datetime.strptime(day, "%Y-%m-%d").replace(hour=C.BACKUP_FIRE_HOUR, tzinfo=_SH)
    return base + timedelta(seconds=_jitter_seconds(day))


def _as_utc_iso(local: datetime) -> str:
    return local.astimezone(timezone.utc).strftime(_ISO)


def _decide(now_cst: datetime, last_success_date: str | None) -> tuple[bool, str]:
    """今日应跑与否 + 自续 next_run_at（UTC ISO）。

    - 同日已成功 → (False, 明日窗)
    - 未到今日窗 → (False, 今日窗 ← worker 到点自动 fire)
    - 窗内/已错过 → (True, 明日窗)  ← 补跑一次（首个可跑时机）
    """
    today = now_cst.strftime("%Y-%m-%d")
    tomorrow = _fire_local((datetime.strptime(today, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d"))
    if last_success_date == today:
        return False, _as_utc_iso(tomorrow)
    today_fire = _fire_local(today)
    if now_cst < today_fire:
        return False, _as_utc_iso(today_fire)
    return True, _as_utc_iso(tomorrow)


async def ensure_schedule() -> int:
    """启动引导：无 in-flight 才补一期（next=now 立即 tick 再由窗判定接管）。"""
    en_route = await db.q_one(_PENDING_SELF_SQL, {"jt": _BACKUP_TYPE})
    if en_route is not None:
        return int(en_route["id"])
    seed: object = None
    today = _now_cst().strftime("%Y-%m-%d")
    latest = await db.q_one(
        "SELECT payload FROM job_task WHERE user_id = :user_id AND type = :jt "
        "ORDER BY id DESC LIMIT 1",
        {"jt": _BACKUP_TYPE},
    )
    if latest is not None and latest["payload"]:
        try:
            state = json.loads(latest["payload"])
        except ValueError:
            state = None
        if isinstance(state, dict) and state.get("last_success_date") == today:
            seed = {
                "last_success_date": today,
                "last_backup_file": state.get("last_backup_file"),
            }
    return await queue.enqueue(_BACKUP_TYPE, seed)  # next_run_at=now → 立即 tick 判窗


async def handle_backup_tick(job_id: int, payload: Any) -> None:
    """窗型 tick：窗判定 →（需跑则 create_backup(daily)）→ 状态携带自续（next=判得窗）。"""
    now = _now_cst()
    today = now.strftime("%Y-%m-%d")
    state: dict[str, Any] = payload if isinstance(payload, dict) else {}
    run_needed, next_fire_utc = _decide(now, state.get("last_success_date"))
    next_state: dict[str, Any] = dict(state)
    if run_needed:
        path = await backup_core.create_backup(backup_core.TAG_DAILY)
        next_state["last_success_date"] = today
        next_state["last_backup_file"] = path.name
    next_state["next_fire_utc"] = next_fire_utc
    await db.execute(
        "UPDATE job_task SET payload = :p WHERE id = :jid AND user_id = :user_id",
        {"p": json.dumps(next_state, ensure_ascii=False), "jid": job_id},
    )
    await queue.enqueue(_BACKUP_TYPE, next_state, next_run_at=next_fire_utc)


# 模块导入期注册（main.py 导入即 register 约定）。
from app.jobs import worker  # noqa: E402

worker.register(_BACKUP_TYPE, handle_backup_tick)
