"""notifications schema（T-091 规则 2）：GET /notifications 契约面。

biz_ref 为可选 JSON 对象（{type, id}）——部分唯 biz_ref 为空行，序列化按
exclude_none 口径省略（T-024 ⑤ 同口径）。
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel


class NotificationItem(BaseModel):
    """契约 §10 行集（严格七字段；biz_ref? 可选键）。"""

    notification_id: int
    channel: Literal["inapp", "webpush"]
    title: str
    body: str
    status: Literal["unread", "read", "pushed", "failed"]
    biz_ref: Optional[dict] = None
    created_at: str


class NotificationsOut(BaseModel):
    """{items:[…], unread_count:int}——items 倒序（created_at DESC, id DESC）。"""

    items: list[NotificationItem]
    unread_count: int
