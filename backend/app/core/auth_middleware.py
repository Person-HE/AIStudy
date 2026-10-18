"""本地身份中间件（T-005 规则 2，security §2 D4 定值）。

- 无 cookie → 下发 `sid = user_id.exp.HMAC-SHA256("user_id|exp", COOKIE_SECRET)`，
  HttpOnly + SameSite=Lax（密钥在本地 config，重启不换）。
- 带 cookie → 校验签名与有效期解析 user_id；签名错/过期 → 重建（v1 恒=LOCAL_USER_ID=1）。
- 多用户扩展位（S1）：cookie 载荷已含 user_id 槽位，未来仅替换"首访自动创建"为"登录绑定"。
"""
from __future__ import annotations

import hashlib
import hmac
import time
from typing import Optional

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.config import settings
from app.core import db

COOKIE_NAME = "sid"
# v1 本地身份为长期会话（单机自用）：400 天有效期，过期与签名错同路径——重建。
# 设计定值说明：任务件/契约未给具体 TTL，取长值避免本地用户被反复登出（偏差登记 REGISTRY）。
SESSION_TTL_S = 400 * 86400


def _secret_bytes() -> bytes:
    return settings.cookie_secret.encode("utf-8")


def sign(user_id: int, exp: int) -> str:
    """HMAC(user_id|exp, COOKIE_SECRET)。"""
    payload = f"{user_id}|{exp}".encode("utf-8")
    return hmac.new(_secret_bytes(), payload, hashlib.sha256).hexdigest()


def build_cookie_value(user_id: int) -> str:
    exp = int(time.time()) + SESSION_TTL_S
    return f"{user_id}.{exp}.{sign(user_id, exp)}"


def parse_cookie_value(raw: str) -> Optional[int]:
    """校验签名与有效期；任何不合返回 None（调用方重建 cookie）。"""
    parts = raw.split(".")
    if len(parts) != 3:
        return None
    uid_s, exp_s, sig = parts
    try:
        user_id, exp = int(uid_s), int(exp_s)
    except ValueError:
        return None
    if exp < int(time.time()):
        return None
    if not hmac.compare_digest(sig, sign(user_id, exp)):
        return None
    return user_id


class LocalIdentityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        needs_issue = True
        user_id: Optional[int] = None
        raw = request.cookies.get(COOKIE_NAME)
        if raw is not None:
            parsed = parse_cookie_value(raw)
            if parsed is not None:
                needs_issue = False
                user_id = parsed
        if user_id is None:
            user_id = db.LOCAL_USER_ID  # v1 恒=1（首访建号在 lifespan 已完成）
        request.state.user_id = user_id
        response = await call_next(request)
        if needs_issue and request.url.path.startswith("/api"):
            response.set_cookie(
                key=COOKIE_NAME,
                value=build_cookie_value(user_id),
                max_age=SESSION_TTL_S,
                httponly=True,  # security §2：HttpOnly
                samesite="lax",  # security §2：SameSite=Lax
                path="/",
                secure=False,  # 回环 http（security §1）
            )
        return response
