"""T-102 一键清除行为数据服务（契约 §11 clear-events；security §5 唯一权威）。

rule 1：POST /data/clear-events body {confirm:true}（契约体，非 "CLEAR" 串）；
非 true → 400 CONFIRM_REQUIRED(#39)，零副作用（无快照、无删除）。
rule 2：清前快照先同步落盘（T-104 create_backup(tag="preclear")→data/backups/preclear-*.db）；
备份失败 → 500 BACKUP_FAILED(#43) 不清除；behavior_event 物理 DELETE（仅此一表——
Achievement/learning_record/check_session 等保留 AC-016-2；ai_conversation/intervention_log
不在清除清单 B27②）。
rule 3：响应 {deleted_count:int}（非嵌套体）。
"""
from __future__ import annotations

from typing import Any

from app.core import backup, db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError


async def clear_events() -> dict[str, int]:
    """清前快照（失败即 #43 中止）→ 物理 DELETE behavior_event → {deleted_count}。"""
    try:
        await backup.create_backup(backup.TAG_PRECLEAR)
    except AppError:
        raise
    except Exception as exc:  # noqa: BLE001 —— 备份失败统一收敛 #43（不清除、零删除）
        raise AppError(ErrorCode.BACKUP_FAILED, details={"phase": "preclear"}) from exc
    cursor = await db.execute("DELETE FROM behavior_event WHERE user_id = :user_id", {})
    return {"deleted_count": int(cursor.rowcount or 0)}


def confirm_ok(body: dict[str, Any]) -> bool:
    """契约体校验：{confirm:true}（布尔 true 字面；非 true → #39 交由 router 抛）。"""
    return body.get("confirm") is True
