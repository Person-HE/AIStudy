"""notifications service（T-091 规则 2/3/4）。

- list_notifications(status)：unread/read/all 过滤；unread 口径=read_at IS NULL
  （含已推送未读——push 辅路投递成功置 status='pushed'，但站内仍未读）；倒序；
  每行七字段（biz_ref 反序列化为 {type,id}，None 行省略）；unread_count 同口径计数。
  分页默认 limit=50（契约头部通用规则），items 取前 50，无查询参数加戏。
- mark_read(id)：幂等——已读（read_at 非空）再调直接返回；未知 id → 404 #2
  （error-handling：表无通知专用登记码，B13）。
- register_review_due_subscriber()：on_review_due 钩子 → notify 站内行
  （biz_ref={type:"review", id:review_task_id}，T-095 点击 → /review）。
  notify 复用调用方（T-072 dispatch）事务连接——钩子订阅体禁自开 tx（core/hooks 约定）。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from app.core import db, hooks
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.notify import notify

_LIST_LIMIT = 50  # 契约通用规则分页默认 limit=50

_STATUS_FILTERS = frozenset({"unread", "read", "all"})


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def list_notifications(status: str) -> dict:
    """契约 §10：{items:[七字段], unread_count}，created_at 倒序。

    status 过滤口径：unread=read_at IS NULL（未读；含 pushed/failed 未读形态）、
    read=read_at IS NOT NULL、all=全部（channel inapp/webpush 均含——铃铛单一列表）。
    """
    if status not in _STATUS_FILTERS:
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            details={"field": [f"status: 非法值 {status!r}（允许 unread/read/all）"]},
        )
    where = "user_id = :user_id AND deleted_at IS NULL"
    if status == "unread":
        where += " AND read_at IS NULL"
    elif status == "read":
        where += " AND read_at IS NOT NULL"
    rows = await db.q(
        "SELECT id, channel, title, body, status, biz_ref, created_at, read_at "
        f"FROM notification WHERE {where} "
        "ORDER BY created_at DESC, id DESC "
        f"LIMIT {_LIST_LIMIT}",  # noqa: S608 — 常量内插，无用户输入
    )
    unread = await db.scalar(
        "SELECT COUNT(*) FROM notification "
        "WHERE user_id = :user_id AND deleted_at IS NULL AND read_at IS NULL"
    )
    items = []
    for r in rows:
        ref = r["biz_ref"]
        parsed = json.loads(ref) if ref else None
        items.append(
            {
                "notification_id": int(r["id"]),
                "channel": r["channel"],
                "title": r["title"],
                "body": r["body"],
                "status": r["status"],
                "biz_ref": parsed,
                "created_at": r["created_at"],
            }
        )
    return {"items": items, "unread_count": int(unread or 0)}


async def mark_read(notification_id: int) -> None:
    """POST /notifications/{id}/read：204 幂等（已读再调 204）；不存在 → 404 #2。"""
    row = await db.q_one(
        "SELECT id, read_at FROM notification "
        "WHERE id = :nid AND user_id = :user_id AND deleted_at IS NULL",
        {"nid": notification_id},
    )
    if row is None:
        raise AppError(
            ErrorCode.RESOURCE_NOT_FOUND, details={"notification_id": notification_id}
        )
    if row["read_at"] is None:
        async with db.tx():
            await db.execute(
                "UPDATE notification SET status = 'read', read_at = :now "
                "WHERE id = :nid AND user_id = :user_id",
                {"nid": notification_id, "now": _now()},
            )


def register_review_due_subscriber() -> None:
    """规则 4a：on_review_due → 一条站内通知（幂等由 notify 同 biz_ref 24h 去重承接）。"""

    async def _on_review_due(payload: dict) -> None:
        title = str(payload.get("title") or "小点")
        task_id = int(payload.get("review_task_id", 0))
        await notify(
            "inapp",
            "到复习时间了",
            f"《{title[:50]}》到复习时点了，花两分钟温一下",
            {"type": "review", "id": task_id},
        )

    hooks.register_review_due(_on_review_due)


register_review_due_subscriber()
