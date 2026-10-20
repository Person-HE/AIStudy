"""core/webpush（T-093 规则 3/4/5）：Web Push 投递链（pywebpush + VAPID）。

- 发送：pywebpush 一体化（加密+VAPID 签名+POST），VAPID 私钥取 .env（T-013 口径：
  base64url 32B 原始私钥，py_vapid.from_string 原生支持）；claims.sub=mailto 常量；
  pywebpush 自动派生 aud/exp。同步网络调用经 asyncio.to_thread 下放线程。
- payload：`{title, body, url}`（rule 3）——url=biz_ref 路由映射（biz_ref_url），
  sw.js notificationclick 以 payload.url 打开对应路由。
- 失败分级（task rule 4 / ops §7）：
  * 410 Gone / 404 → push_subscription.disabled_at=now()（软禁用，非物理删行——
    domain §2 列职责；恢复=订阅端重新 POST 复活），该端点不重试；
  * 其他错误 → 重试 1 次；重试仍败 → notification.status='failed' + AppError
    #38 PUSH_DELIVERY_FAILED（error §2 表——触发方收到表示「已降级站内」）。
  * 部分端点成功、部分终败：视为送达（pushed），失败端点按上行处理、不抛 #38。
- 降级站内：channel='webpush' 行终败后补插 channel='inapp' 孪生行（直接落行，
  绕过 core/notify 的 biz_ref 24h 去重——孪生行与原行同 biz_ref，走 notify 会被
  折叠进 webpush 行而失去"铃铛可达"语义）；inapp 行本身即降级形态，无需补插。
- push_enabled 开关（T-092 rule 3，静默跳过无错误码）：user_setting push_enabled
  非 '1'（含缺行，与前端 GET /settings 口径一致）→ 不投递；行保持 unread。
- 幂等闸：notification 已离开 unread（pushed/failed/read）→ 不再发送。
- /push/test 与本链共用；dispatch（T-092）收到 #38 后仅记日志——降级行已保证可达。
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from app.config import settings
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

_ISO = "%Y-%m-%dT%H:%M:%SZ"

VAPID_SUB_MAILTO = "mailto:aistudy@local.app"  # VAPID claims.sub（规范要求 mailto/contact）

# 终态排除闸：仅 unread 行参与投递；pushed/read 已送达、failed 已降级，均不再发。
_DELIVERABLE_STATUSES = frozenset({"unread"})
_GONE_CODES = frozenset({404, 410})


class PushSendError(Exception):
    """单端点投递失败（非 410/404 直接终态的原始异常包装；gone=端点永久失效）。"""

    def __init__(self, message: str, *, gone: bool = False) -> None:
        super().__init__(message)
        self.gone = gone


SenderType = Callable[[dict[str, Any], str], Awaitable[None]]

_sender: SenderType | None = None


def set_push_sender(sender: SenderType | None) -> None:
    """测试注入 seam（验收"mock transport"）；None=恢复 pywebpush 真发送。"""
    global _sender
    _sender = sender


def _webpush_sync(subscription_info: dict[str, Any], payload_json: str) -> None:
    from pywebpush import WebPushException, webpush

    try:
        webpush(
            subscription_info=subscription_info,
            data=payload_json,
            vapid_private_key=settings.vapid_private_key,
            vapid_claims={"sub": VAPID_SUB_MAILTO},
        )
    except WebPushException as exc:
        resp = getattr(exc, "response", None)
        status = getattr(resp, "status_code", None)
        raise PushSendError(str(exc), gone=status in _GONE_CODES) from exc
    except Exception as exc:  # 网络层/编码层失败同按投递失败口径（重试后降级）
        raise PushSendError(str(exc), gone=False) from exc


async def _default_send(subscription_info: dict[str, Any], payload_json: str) -> None:
    await asyncio.to_thread(_webpush_sync, subscription_info, payload_json)


def biz_ref_url(biz_ref: str | None) -> str:
    """biz_ref JSON {type,id} → sw 点击路由（T-095 前端消费同表）：review→/review、
    media→/learn/{lp_id}、decompose→/plan，其余/缺省/坏 JSON → "/"（T-013 默认路由）。"""
    if not biz_ref:
        return "/"
    try:
        ref = json.loads(biz_ref)
    except ValueError:
        return "/"
    if not isinstance(ref, dict):
        return "/"
    ref_type = ref.get("type")
    if ref_type == "review":
        return "/review"
    if ref_type == "media":
        raw = ref.get("id")
        try:
            return f"/learn/{int(raw)}"
        except (TypeError, ValueError):
            return "/"
    if ref_type == "decompose":
        return "/plan"
    return "/"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


async def push_send(notification_id: int) -> None:
    """对一条通知执行 Push 投递（rule 5：dispatch 推送步与 /push/test 共用）。

    - 行不存在/软删 → ValueError（内部契约调用错误，非用户态）。
    - status 非 unread / push_enabled 非 '1' / 无有效订阅 → 静默返回（无码）。
    - 终败 → status='failed' + webpush 行补插 inapp 孪生降级行 + raise #38。
    """
    row = await db.q_one(
        "SELECT id, channel, title, body, biz_ref, status FROM notification "
        "WHERE id = :nid AND user_id = :user_id AND deleted_at IS NULL",
        {"nid": notification_id},
    )
    if row is None:
        raise ValueError(f"push_send 目标通知不存在或已软删: {notification_id}")
    if row["status"] not in _DELIVERABLE_STATUSES:
        return  # 幂等闸：已终态不再投递
    if not await _push_enabled():
        return  # T-092 rule 3：开关关断静默跳过（无错误码）
    subs = await db.q(
        "SELECT id, endpoint, p256dh, auth FROM push_subscription "
        "WHERE user_id = :user_id AND deleted_at IS NULL AND disabled_at IS NULL "
        "ORDER BY id"
    )
    if not subs:
        return  # AC-012-2：未订阅静默降级（/push/test 显式调用在前置 409 #37）
    payload = json.dumps(
        {
            "title": row["title"],
            "body": row["body"],
            "url": biz_ref_url(row["biz_ref"]),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    sender = _sender or _default_send
    succeeded = False
    for sub in subs:
        sub_info = {
            "endpoint": sub["endpoint"],
            "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]},
        }
        for attempt in (1, 2):
            try:
                await sender(sub_info, payload)
            except PushSendError as exc:  # noqa: PERF203 — 端点数量小，重试清晰胜于折叠
                if exc.gone:
                    # 410/404 → 软禁用该端点，不重试（rule 4）；后续发送跳过（active 过滤）
                    await db.execute(
                        "UPDATE push_subscription SET disabled_at = :now "
                        "WHERE id = :sub_id AND user_id = :user_id AND deleted_at IS NULL",
                        {"sub_id": sub["id"], "now": _utc_now()},
                    )
                    break
                if attempt == 2:
                    break  # 终败于该端点
                continue  # rule 4: 其他错误重试 1 次
            else:
                succeeded = True
                break
    if not succeeded:
        await db.execute(
            "UPDATE notification SET status = 'failed' "
            "WHERE id = :nid AND user_id = :user_id AND deleted_at IS NULL",
            {"nid": notification_id},
        )
        if row["channel"] == "webpush":
            # 降级站内：直接落孪生 inapp 行（绕 core/notify 的 biz_ref 24h 去重——
            # 见模块 docstring；与原行同 biz_ref 走 notify 会折叠回 webpush 行）
            await db.execute(
                "INSERT INTO notification "
                "(user_id, channel, title, body, status, biz_ref, created_at) "
                "VALUES (:user_id, 'inapp', :title, :body, 'unread', :ref, :now)",
                {"title": row["title"], "body": row["body"],
                 "ref": row["biz_ref"], "now": _utc_now()},
            )
        raise AppError(ErrorCode.PUSH_DELIVERY_FAILED)
    await db.execute(
        "UPDATE notification SET status = 'pushed' "
        "WHERE id = :nid AND user_id = :user_id AND deleted_at IS NULL",
        {"nid": notification_id},
    )


async def _push_enabled() -> bool:
    value = await db.scalar(
        "SELECT value FROM user_setting "
        "WHERE user_id = :user_id AND key = 'push_enabled' AND deleted_at IS NULL"
    )
    return value == "1"


async def has_active_subscription() -> bool:
    """/push/test 前置 409 #37 判据：存在未软删且未禁用的订阅端点。"""
    row = await db.q_one(
        "SELECT id FROM push_subscription "
        "WHERE user_id = :user_id AND deleted_at IS NULL AND disabled_at IS NULL "
        "LIMIT 1"
    )
    return row is not None


__all__ = [
    "PushSendError", "VAPID_SUB_MAILTO", "biz_ref_url", "has_active_subscription",
    "push_send", "set_push_sender",
]
