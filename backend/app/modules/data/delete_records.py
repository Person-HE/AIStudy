"""T-107 数据档案删除服务（契约 §11 DELETE /data/records；security §5 权威）。

rule 1：body {confirm:true, scope:"all"|"behavior"|"learning"}；confirm 非 true →
400 CONFIRM_REQUIRED(#39)（router 层闸，与 T-102 同形态）；scope 枚举外 → 422 #1 field=scope。
rule 2a：learning=学习档案**软删**（deleted_at=now，security §5 级联清单 16 表——
check_session/review_task/learning_record/achievement/diagnostic_result/ai_conversation/
notification + 业务主树 knowledge_base/goal/learning_path/plan/checklist_item/
learning_point/lesson_media/knowledge_doc/knowledge_point），30 天恢复窗口
（POST /data/restore 可撤销；超窗 purge 物理清）；behavior_event 不动。
rule 2b：behavior=behavior_event 物理 DELETE（语义同 clear-events——清前 preclear
快照失败→#43；成就等保留 AC-016-2）。
rule 2c：all=两档合并（先快照→软删+物理删），soft_deleted 含两部分计数。
响应 {soft_deleted:{表:计数}, restore_until:str(=now+30d ISO——D2 窗口径)；
behavior 物理删计数并入 soft_deleted（契约形状恒定，key 名 B17 登记）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core import backup, db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

_SCOPES: tuple[str, ...] = ("all", "behavior", "learning")
_ISO_D = "%Y-%m-%dT%H:%M:%SZ"
_WINDOW_DAYS = 30  # D2 定值（与 SOFT_DELETE_WINDOW_DAYS 一致；独立字面防 import 环）

# security §5 软删级联清单（domain-model §2；behavior_event/ai_call_log/
# intervention_log/push_subscription/user_setting/job_task 不属学习档案）。
_LEARNING_ORDER: tuple[str, ...] = (
    "learning_point",
    "check_session",
    "review_task",
    "learning_record",
    "achievement",
    "diagnostic_result",
    "knowledge_point",
    "knowledge_doc",
    "ai_conversation",
    "notification",
    "lesson_media",
    "checklist_item",
    "plan",
    "learning_path",
    "goal",
    "knowledge_base",
)

_SOFT_SQL = (
    "UPDATE {table} SET deleted_at = :ts WHERE user_id = :user_id AND deleted_at IS NULL"
)


def validate_scope(body: dict[str, Any]) -> str:
    scope = body.get("scope")
    if scope not in _SCOPES:
        raise AppError(ErrorCode.VALIDATION_ERROR, details={"field": "scope"})
    return str(scope)


async def _snapshot_for_physical() -> None:
    """behavior/ 触物理删档先落 preclear 快照（失败→#43 中止，与 clear-events 同序）。"""
    try:
        await backup.create_backup(backup.TAG_PRECLEAR)
    except AppError:
        raise
    except Exception as exc:  # noqa: BLE001 —— 备份失败统一收敛 #43（零删除）
        raise AppError(ErrorCode.BACKUP_FAILED, details={"phase": "preclear"}) from exc


async def _soft_delete_learning(now_s: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for table in _LEARNING_ORDER:
        cursor = await db.execute(_SOFT_SQL.format(table=table), {"ts": now_s})
        n = int(cursor.rowcount or 0)
        if n:
            counts[table] = n
    return counts


async def _physical_delete_behavior() -> int:
    cursor = await db.execute("DELETE FROM behavior_event WHERE user_id = :user_id", {})
    return int(cursor.rowcount or 0)


async def delete_records(body: dict[str, Any]) -> dict[str, Any]:
    """scope 分档执行；returns {soft_deleted:…counts, restore_until}（B17 契约形状）。"""
    scope = validate_scope(body)
    now = datetime.now(timezone.utc)
    soft: dict[str, int] = {}

    if scope in ("behavior", "all"):  # 物理删档：先快照（learning-only 软删不需要）
        await _snapshot_for_physical()

    if scope in ("learning", "all"):
        soft = await _soft_delete_learning(now.strftime(_ISO_D))

    if scope in ("behavior", "all"):
        n = await _physical_delete_behavior()
        soft["behavior_event"] = n  # 物理删计数并入（B17 契约形状;不可恢复面）

    return {
        "soft_deleted": soft,
        "restore_until": (now + timedelta(days=_WINDOW_DAYS)).strftime(_ISO_D),
    }
