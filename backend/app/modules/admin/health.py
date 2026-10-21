"""admin/health 聚合（T-106，契约 §12 第 2 端点；ops §8 本地监控三件套之二三）。

- GET /admin/health：{uptime_s, db_ok, worker:{pending, running, failed_24h},
  errors_24h:{code:count}, backups:{latest, count}, push:{subs}, warnings:[str]}。
- warnings 两规则（契约 §12 注）：failed job>0；daily 备份超 36h（HEALTH_MAX_H）
  ——含池空（从未成功）情形。warnings 非空即异常面。
- errors_24h：结构化 JSON 日志聚合——扫当日 app-*.log 尾部最后 20k 行，
  level=ERROR 行按 code 计数；无当天文件→空表。
- backups.latest=daily 池 mtime 最新的 aistudy-*.db 文件名（count=池内份数）。
- 全部聚合读（db.ops 口；T-106 无出网——红线纯本地，仅标 stdlib/os 面）。
- 控制台摘要（D6 定值格式）由 format_console 产出，10min 打印见 jobs/tasks/health_print。
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import constants as C
from app.core import db, logging as app_logging

_BOOT = time.monotonic()  # 进程面板 uptime 起点（模块导入≈启动）

_ERRORS_WINDOW_LINES = 20_000  # 行数上限保护：只扫当日最后 20k 行


def pool_latest() -> tuple[str | None, int]:
    """daily 备份池 (latest 文件名|None, 份数)；mtime 新→旧（.part 排除）。"""
    from app.core.backup import backups_dir

    d = backups_dir()
    if not d.is_dir():
        return None, 0
    files = [p for p in d.glob("aistudy-*.db")]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return (files[0].name, len(files)) if files else (None, 0)


def backup_age_h(latest: str | None) -> float | None:
    """latest 备份的 mtime 距今小时数（池空→None）。"""
    from app.core.backup import backups_dir

    if latest is None:
        return None
    p = backups_dir() / latest
    if not p.is_file():
        return None
    return (time.time() - p.stat().st_mtime) / 3600.0


def errors_24h() -> dict[str, int]:
    """当日日志 ERROR 行 code 计数（尾部 20k 行保护；坏行跳过）。"""
    out: dict[str, int] = {}
    try:
        path = app_logging.today_log_path()
        tail = path.read_text(encoding="utf-8", errors="replace").splitlines()[-_ERRORS_WINDOW_LINES:]
    except OSError:
        return out
    for line in tail:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if rec.get("level") != "ERROR":
            continue
        code = rec.get("code")
        if code:
            out[str(code)] = out.get(str(code), 0) + 1
    return out


def warnings_of(failed_24h: int, latest: str | None, age_h: float | None) -> list[str]:
    out: list[str] = []
    if failed_24h > 0:
        out.append(f"failed_jobs:{failed_24h}")
    if age_h is None or age_h > C.BACKUP_HEALTH_MAX_H:
        out.append(f"backup_stale:{C.BACKUP_HEALTH_MAX_H}h")
    return out


async def health_snapshot() -> dict[str, Any]:
    """契约 §12 聚合体（GET /admin/health 与 10min 控制台摘要共用数据源）。"""
    db_ok = True
    try:
        await db.ops_q_one("SELECT 1 AS ok")
    except Exception:  # noqa: BLE001 —— db 面故障即健康面记录，不抛
        db_ok = False

    def _iso(offset_s: int) -> str:
        return (datetime.now(timezone.utc) - timedelta(seconds=offset_s)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )

    pend = await db.ops_q_one("SELECT COUNT(*) AS c FROM job_task WHERE status = 'pending'")
    run = await db.ops_q_one("SELECT COUNT(*) AS c FROM job_task WHERE status = 'running'")
    fail = await db.ops_q_one(
        "SELECT COUNT(*) AS c FROM job_task WHERE status = 'failed' AND updated_at >= :c",
        {"c": _iso(24 * 3600)},
    )
    subs = await db.ops_q_one(
        "SELECT COUNT(*) AS c FROM push_subscription WHERE deleted_at IS NULL"
    )
    latest, count = pool_latest()
    age_h = backup_age_h(latest)
    failed_24h = int(fail["c"]) if fail else 0

    return {
        "uptime_s": int(time.monotonic() - _BOOT),
        "db_ok": db_ok,
        "worker": {
            "pending": int(pend["c"]) if pend else 0,
            "running": int(run["c"]) if run else 0,
            "failed_24h": failed_24h,
        },
        "errors_24h": errors_24h(),
        "backups": {"latest": latest, "count": count},
        "push": {"subs": int(subs["c"]) if subs else 0},
        "warnings": warnings_of(failed_24h, latest, age_h),
    }


def format_console(snap: dict[str, Any]) -> str:
    """D6 定值行：[health] uptime_s=… db_ok=true|false pending=n running=n
    failed_24h=n warnings=[逗号分隔，空则空串]。"""
    worker = snap["worker"]
    return (
        f"[health] uptime_s={int(snap['uptime_s'])} "
        f"db_ok={'true' if snap['db_ok'] else 'false'} "
        f"pending={worker['pending']} running={worker['running']} "
        f"failed_24h={worker['failed_24h']} warnings=[{','.join(snap['warnings'])}]"
    )


__all__ = [
    "health_snapshot",
    "format_console",
    "pool_latest",
    "backup_age_h",
    "errors_24h",
    "warnings_of",
]
