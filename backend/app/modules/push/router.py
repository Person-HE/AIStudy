"""push 路由（T-013 骨架 + T-093 三端点）。

- GET    /push/vapid-public-key（T-013 经用户裁决新增，契约 52→53，REGISTRY CR 登记）
- POST   /push/subscriptions（T-093 rule 1；204 upsert by endpoint 幂等）
- DELETE /push/subscriptions/{id}（T-093 rule 1；204 软退还，非 二.10 危险类无需 confirm）
- POST   /push/test（T-093 rule 2；202 {notification_id}，未订阅 409 #37）
"""
from __future__ import annotations

from fastapi import APIRouter

from app.config import settings
from app.modules.push import service
from app.modules.push.schema import PushSubscriptionIn

router = APIRouter(tags=["push"])


@router.get("/push/vapid-public-key")
async def get_vapid_public_key() -> dict[str, str]:
    if not settings.vapid_public_key:
        # lifespan 已 ensure；直连单测路由时兜底，避免返回空串造成前端订阅坏 key
        from app.core.vapid import ensure_vapid_keys

        ensure_vapid_keys()
    return {"public_key": settings.vapid_public_key}


@router.post("/push/subscriptions", status_code=204)
async def post_push_subscription(body: PushSubscriptionIn) -> None:
    # 契约 §10：重复注册幂等（体形由 schema 必填校验，缺 keys → 422 #1）
    await service.subscribe(body.endpoint, body.keys.model_dump())


@router.delete("/push/subscriptions/{subscription_id}", status_code=204)
async def delete_push_subscription(subscription_id: int) -> None:
    await service.unsubscribe(subscription_id)


@router.post("/push/test", status_code=202)
async def post_push_test() -> dict[str, int]:
    notification_id = await service.push_test()
    return {"notification_id": notification_id}
