"""kbs 服务（T-031；契约 §4 抽象 rules 1~5）。

映射表（03-knowledge-domain.md T-031 业务规则→实现位置）：
- 规则 1 POST /kbs → create_kb()：quota=20→#46 先判、同名未软删→409 #12、201 三字段；
  无 goal_id 参数（契约无此字段，目标库由 T-023 建）。
- 规则 2 GET /kbs → list_kbs()：{kb_id,name,description?,doc_count,point_count}+未软删统计
  （doc_count/kb 内 doc、point_count/kb 内 kp，纵向子查询，不含 doc 自身软删遗漏）。
- 规则 3 DELETE /kbs/{id} → delete_kb()：confirm 缺失/非 true→400 #39；#13 未找到；
  同 tx 内 cascade_soft_delete_kb 四层软删（kb→lp→doc→kp，幂等）。
- 规则 4 无 GET /kbs/{kb_id} 详情端点（契约 §4 未列）。
- 规则 5 错误汇总：#13/#12/#46/#39。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.config.constants import KB_ACTIVE_QUOTA
from app.core import db
from app.core.cascade import cascade_soft_delete_kb
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


async def create_kb(name: str, description: str | None) -> dict[str, Any]:
    async with db.tx():
        count = await db.scalar(
            "SELECT COUNT(*) FROM knowledge_base WHERE user_id = :user_id AND deleted_at IS NULL",
            {},
        )
        if count >= KB_ACTIVE_QUOTA:
            raise AppError(ErrorCode.KB_LIMIT, details={"quota": KB_ACTIVE_QUOTA})
        dup = await db.q_one(
            "SELECT id FROM knowledge_base WHERE user_id = :user_id AND name = :n AND deleted_at IS NULL",
            {"n": name},
        )
        if dup is not None:
            raise AppError(ErrorCode.KB_NAME_EXISTS, details={"name": name})
        row = await db.q_one(
            "INSERT INTO knowledge_base (user_id, name, description, created_at) "
            "VALUES (:user_id, :n, :d, :now) RETURNING id, created_at",
            {"n": name, "d": description, "now": _utc_now()},
        )
    return {"kb_id": row["id"], "name": name, "created_at": row["created_at"]}


async def list_kbs() -> list[dict[str, Any]]:
    rows = await db.q(
        "SELECT kb.id AS kb_id, kb.name, kb.description, "
        "(SELECT COUNT(*) FROM knowledge_doc d WHERE d.kb_id = kb.id AND d.deleted_at IS NULL) AS doc_count, "
        "(SELECT COUNT(*) FROM knowledge_point p WHERE p.kb_id = kb.id AND p.deleted_at IS NULL) AS point_count "
        "FROM knowledge_base kb "
        "WHERE kb.user_id = :user_id AND kb.deleted_at IS NULL ORDER BY kb.id",
        {},
    )
    return [dict(r) for r in rows]


async def delete_kb(kb_id: int, confirmed: bool) -> None:
    """危险删除类（constitution 二.10）：confirm 缺失/非 true→#39；软删级联同 tx。"""
    if not confirmed:
        raise AppError(ErrorCode.CONFIRM_REQUIRED, details={"kb_id": kb_id})
    row = await db.q_one(
        "SELECT id FROM knowledge_base WHERE id = :kid AND user_id = :user_id AND deleted_at IS NULL",
        {"kid": kb_id},
    )
    if row is None:
        raise AppError(ErrorCode.KB_NOT_FOUND, details={"kb_id": kb_id})
    async with db.tx():
        await cascade_soft_delete_kb(kb_id)


__all__ = ["create_kb", "delete_kb", "list_kbs"]
