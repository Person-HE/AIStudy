"""T-103 软删恢复服务（契约 §11 POST /data/restore；D2 30 天恢复窗口）。

规则：body {target_id:int, table:str}（B17 契约体）→ 该行及其 T-037 级联软删树
deleted_at→NULL；超窗（deleted_at < now-SOFT_DELETE_WINDOW_DAYS）→ 410
RESTORE_WINDOW_EXPIRED(#40)；同名唯一冲突（恢复 KB 与现用同名）→ 422 VALIDATION_ERROR(#1，
RESTORE_NAME_CONFLICT 语义)；已恢复/不存在行 → 204 no-op（二次恢复幂等）。
无 GET /data/deleted 端点（B19 契约外）；白名单=级联树成员集（cascade 域=kb 树）。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.config.constants import SOFT_DELETE_WINDOW_DAYS
from app.core import db
from app.core.cascade import restore_cascade_kb
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

_ISO = "%Y-%m-%dT%H:%M:%SZ"
RESTORE_TABLE = "knowledge_base"  # T-037 cascade 逆操作域（级联树唯此一族）


def _is_expired(deleted_at: str, now: datetime) -> bool:
    ts = datetime.strptime(deleted_at, _ISO).replace(tzinfo=timezone.utc)
    return ts <= now - timedelta(days=SOFT_DELETE_WINDOW_DAYS)


async def restore_row(body: dict[str, Any], *, now: datetime | None = None) -> None:
    """恢复窗口内撤销删除（204 无体；超窗/同名冲突各归各码）。"""
    target = body.get("target_id")
    table = body.get("table")
    if not isinstance(target, int) or not isinstance(table, str):
        raise AppError(ErrorCode.VALIDATION_ERROR, details={"field": "table"})
    if table != RESTORE_TABLE:
        raise AppError(ErrorCode.VALIDATION_ERROR, details={"field": "table"},)
    stamp = now if now is not None else datetime.now(timezone.utc)
    row = await db.q_one(
        "SELECT id, name, deleted_at FROM knowledge_base "
        "WHERE user_id = :user_id AND id = :tid",
        {"tid": target},
    )
    if row is None or row["deleted_at"] is None:
        return  # 不存在或未软删/已恢复：二次恢复 no-op 204
    if _is_expired(row["deleted_at"], stamp):
        raise AppError(ErrorCode.RESTORE_WINDOW_EXPIRED)
    conflict = await db.q_one(
        "SELECT id FROM knowledge_base WHERE user_id = :user_id AND name = :n "
        "AND id != :tid AND deleted_at IS NULL",
        {"n": row["name"], "tid": target},
    )
    if conflict is not None:
        raise AppError(ErrorCode.VALIDATION_ERROR, details={"field": "name"})
    await restore_cascade_kb(target)
