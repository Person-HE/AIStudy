"""notifications router（T-091 规则 2/3；契约 §10 仅两端点）。

- GET  /notifications?status=unread|read|all
- POST /notifications/{id}/read → 204（幂等）
- 无 read-all 端点（契约外 B19——路由表断言在 test_t091_notifications.py）。
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter

from app.modules.notifications import service
from app.modules.notifications.schema import NotificationsOut

router = APIRouter(tags=["notifications"])


@router.get(
    "/notifications",
    response_model=NotificationsOut,
    response_model_exclude_none=True,
)
async def get_notifications(
    status: Literal["unread", "read", "all"] = "all",
) -> dict:
    # 契约 §10：query 仅 status；非法值由 Literal 422（VALIDATION_ERROR #1 管网）。
    # response_model=NotificationsOut 接活 schema.py（BUG-003 方案 A：手拼 dict
    # 不再裸奔，契约七字段形状由 pydantic 校验兜底；biz_ref? 按 exclude_none 省略）。
    return await service.list_notifications(status)


@router.post("/notifications/{notification_id}/read", status_code=204)
async def post_notification_read(notification_id: int) -> None:
    await service.mark_read(notification_id)
