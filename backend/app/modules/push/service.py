"""push 服务（T-093 rule 1/2）：订阅 upsert、退订软删、测试推送自检。

- POST /push/subscriptions：同 endpoint 幂等 upsert（重复注册 204 不加行）；
  重注册复活 disabled_at（端点重订阅代表客户端密钥重生成，旧禁用应清）。
  软删行不复活——删除是用户显式意图；同 endpoint 再订则插入新行。
- DELETE /push/subscriptions/{id}：软删（deleted_at=now，恢复窗口归 T-103）；
  不存在/非本租户 → 404 #2（表内无订阅专属 NOT_FOUND——B13）。
- POST /push/test：先查有效订阅 → 无 → 409 #37（行不落；B20 已删 PUSH_DISABLED）；
  有 → 建 channel='webpush' 自检行 → push_send 同步投递 → 202 {notification_id}；
  发送端点终败会在 /push/test 中以 500 #38 上抛（验收「失败→#38 且站内降级行存在」）。
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.webpush import has_active_subscription, push_send

TEST_PUSH_TITLE = "测试推送"
TEST_PUSH_BODY = "收到了就代表 Web Push 链路已通"

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


async def subscribe(endpoint: str, keys: dict[str, str]) -> None:
    p256dh = keys["p256dh"]
    auth = keys["auth"]
    async with db.tx():
        cur = await db.execute(
            "UPDATE push_subscription SET p256dh = :p256dh, auth = :auth, disabled_at = NULL "
            "WHERE user_id = :user_id AND endpoint = :endpoint AND deleted_at IS NULL",
            {"endpoint": endpoint, "p256dh": p256dh, "auth": auth},
        )
        if cur.rowcount == 0:
            await db.execute(
                "INSERT INTO push_subscription (user_id, endpoint, p256dh, auth, created_at) "
                "VALUES (:user_id, :endpoint, :p256dh, :auth, :now)",
                {"endpoint": endpoint, "p256dh": p256dh, "auth": auth, "now": _utc_now()},
            )


async def unsubscribe(subscription_id: int) -> None:
    row = await db.q_one(
        "SELECT id FROM push_subscription "
        "WHERE user_id = :user_id AND id = :sub_id AND deleted_at IS NULL",
        {"sub_id": subscription_id},
    )
    if row is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND)
    await db.execute(
        "UPDATE push_subscription SET deleted_at = :now "
        "WHERE user_id = :user_id AND id = :sub_id AND deleted_at IS NULL",
        {"sub_id": subscription_id, "now": _utc_now()},
    )


async def push_test() -> int:
    """自检推送：未订阅 409 #37（行不落）；有订阅 → 行落 + 同步投递。"""
    if not await has_active_subscription():
        raise AppError(ErrorCode.PUSH_NOT_SUBSCRIBED)
    cur = await db.execute(
        "INSERT INTO notification "
        "(user_id, channel, title, body, status, biz_ref, created_at) "
        "VALUES (:user_id, 'webpush', :title, :body, 'unread', NULL, :now)",
        {"title": TEST_PUSH_TITLE, "body": TEST_PUSH_BODY, "now": _utc_now()},
    )
    notification_id = int(cur.lastrowid)
    # 可达兜底夹具：无 biz_ref → payload.url="/"；投递终败会 500 #38（降级行由 push_send 落）
    await push_send(notification_id)
    return notification_id
