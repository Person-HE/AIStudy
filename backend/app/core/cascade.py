"""级联软删（T-031 落位提前裁定；domain-model §5、security §5 级联清单）。

cascade_soft_delete_kb(kb_id)：删库时同库域内 kb→learning_point→knowledge_doc→
knowledge_point 四层置 deleted_at（同 tx 由调用方包裹），幂等（重复调用 no-op）。
恢复逆操作由 T-103 restore 体系承担（T-037 补测），本文件不做加戏扩展。
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.core import db

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


async def cascade_soft_delete_kb(kb_id: int, *, ts: str | None = None) -> None:
    """该库 kb 与下属 doc/point(kp)/lp 全部软删（链接库内 kp_id 归属，非物理删）。

    语法级幂等：每层 WHERE deleted_at IS NULL，重复调用不覆盖原软删时间戳。
    """
    mark = ts or _utc_now()
    await db.execute(
        "UPDATE learning_point SET deleted_at = :ts "
        "WHERE user_id = :user_id AND deleted_at IS NULL AND kp_id IN "
        "(SELECT id FROM knowledge_point WHERE user_id = :user_id AND kb_id = :kb)",
        {"ts": mark, "kb": kb_id},
    )
    await db.execute(
        "UPDATE knowledge_doc SET deleted_at = :ts "
        "WHERE user_id = :user_id AND deleted_at IS NULL AND kb_id = :kb",
        {"ts": mark, "kb": kb_id},
    )
    await db.execute(
        "UPDATE knowledge_point SET deleted_at = :ts "
        "WHERE user_id = :user_id AND deleted_at IS NULL AND kb_id = :kb",
        {"ts": mark, "kb": kb_id},
    )
    await db.execute(
        "UPDATE knowledge_base SET deleted_at = :ts "
        "WHERE user_id = :user_id AND deleted_at IS NULL AND id = :kb",
        {"ts": mark, "kb": kb_id},
    )


async def restore_cascade_kb(kb_id: int) -> None:
    """T-037 cascade 逆操作（T-103 restore）：kb 树 kb→doc→kp→lp 全部 deleted_at→NULL。

    语义幂等：已恢复行 WHERE deleted_at IS NOT NULL 不重复触碰；树内顺序无 FK 约束
    （软删只是字段，恢复顺序无关）。
    """
    await db.execute(
        "UPDATE knowledge_base SET deleted_at = NULL "
        "WHERE user_id = :user_id AND id = :kb AND deleted_at IS NOT NULL",
        {"kb": kb_id},
    )
    await db.execute(
        "UPDATE knowledge_doc SET deleted_at = NULL "
        "WHERE user_id = :user_id AND kb_id = :kb AND deleted_at IS NOT NULL",
        {"kb": kb_id},
    )
    await db.execute(
        "UPDATE knowledge_point SET deleted_at = NULL "
        "WHERE user_id = :user_id AND kb_id = :kb AND deleted_at IS NOT NULL",
        {"kb": kb_id},
    )
    await db.execute(
        "UPDATE learning_point SET deleted_at = NULL "
        "WHERE user_id = :user_id AND deleted_at IS NOT NULL AND kp_id IN "
        "(SELECT id FROM knowledge_point WHERE user_id = :user_id AND kb_id = :kb)",
        {"kb": kb_id},
    )


__all__ = ["cascade_soft_delete_kb", "restore_cascade_kb"]
