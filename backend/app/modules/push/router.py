"""push 路由骨架（T-013）：仅 VAPID 公钥只读端点。

订阅注册/取消/测试推送（POST /push/subscriptions、DELETE、/push/test）由通知域 T-093 实现；
本端点为 T-013 经用户裁决新增（契约 52→53，REGISTRY CR 登记），供前端 pushManager.subscribe
取 applicationServerKey。
"""
from __future__ import annotations

from fastapi import APIRouter

from app.config import settings

router = APIRouter(tags=["push"])


@router.get("/push/vapid-public-key")
async def get_vapid_public_key() -> dict[str, str]:
    if not settings.vapid_public_key:
        # lifespan 已 ensure；直连单测路由时兜底，避免返回空串造成前端订阅坏 key
        from app.core.vapid import ensure_vapid_keys

        ensure_vapid_keys()
    return {"public_key": settings.vapid_public_key}
