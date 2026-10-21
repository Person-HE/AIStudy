"""jobs/tasks/health_print（T-106；ops §8 D6 回改定值）：10min 控制台摘要，自续一期。

- 启动引导 ensure_schedule（lifespan）无 in-flight 才补一期（next=now 立即首印一次）；
  handle 打印 → enqueue 自续 next_run_at=now+HEALTH_PRINT_INTERVAL_S。
- 摘要数据源=契约 §12 GET /admin/health 同款聚合读（modules/admin health_snapshot）。
- 格式定值（D6）：`[health] uptime_s={int} db_ok={true|false} pending={int}
  running={int} failed_24h={int} warnings=[{逗号分隔，空则空串}]`。
- 打印失败只记日志不中断服务（try/except 包裹，stdout 故障=WARNING 不退避）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from app.config.constants import HEALTH_PRINT_INTERVAL_S
from app.core import logging as app_logging
from app.core import db
from app.jobs import queue
from app.jobs.types import JobType

_PRINT_TYPE = JobType.HEALTH_PRINT.value
_ISO_D = "%Y-%m-%dT%H:%M:%SZ"

_PENDING_SELF_SQL = (
    "SELECT id FROM job_task WHERE user_id = :user_id AND type = :jt "
    "AND status IN ('pending','running')"
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO_D)


def emit_console_line(line: str) -> None:
    """stdout 控制台打印（失败只记 WARNING 不中断——ops §8 口径）。"""
    try:
        print(line, flush=True)
    except Exception:  # noqa: BLE001 —— 控制台关闭/重定向故障不致命
        app_logging.log_event("WARNING", "HEALTH_PRINT_FAILED", "console print failed")


async def handle_health_tick(job_id: int, payload: object) -> None:
    """打印一行 D6 定值摘要 → 自续 +600s（payload 携带 printed_at）。"""
    from app.modules.admin import health as mod_health

    snap = await mod_health.health_snapshot()
    emit_console_line(mod_health.format_console(snap))
    await db.execute(
        "UPDATE job_task SET payload = :p WHERE id = :jid AND user_id = :user_id",
        {"p": json.dumps({"printed_at": _utc_now()}, ensure_ascii=False), "jid": job_id},
    )
    next_at = (datetime.now(timezone.utc) + timedelta(seconds=HEALTH_PRINT_INTERVAL_S)).strftime(_ISO_D)
    await queue.enqueue(_PRINT_TYPE, {"printed_at": _utc_now()}, next_run_at=next_at)


async def ensure_schedule() -> int:
    """启动引导：无 in-flight 才补一期（立即首印一次，next 自续 +600s）。"""
    en_route = await db.q_one(_PENDING_SELF_SQL, {"jt": _PRINT_TYPE})
    if en_route is not None:
        return int(en_route["id"])
    return await queue.enqueue(_PRINT_TYPE, None)  # next_run_at=now → 立即执行


# 模块导入期注册（main.py 导入即 register 约定）。
from app.jobs import worker  # noqa: E402

worker.register(_PRINT_TYPE, handle_health_tick)
