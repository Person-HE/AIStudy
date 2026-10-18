"""users 模块 service（T-005：首访建号、/me、设置白名单）。

对应设计：security §2（D4 定值）、interaction-spec §1、architecture §5、error #5。
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Any

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

LOCAL_ID = 1  # v1 固定本地用户 id（architecture §5：users 表仅 1 行）
NICKNAME_MAX = 20  # 契约 §1 PATCH /me nickname(1..20)
SETTING_WHITELIST = frozenset({"nickname", "push_enabled"})  # 任务规则 4；其余 key→#5
PUSH_ENABLED_VALUES = frozenset({"1", "0"})


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def ensure_local_user() -> int:
    """首访自动创建唯一本地 user（id=1）并绑定租户注入位（security §2）。

    幂等：已有行则原样返回（device_fp 不重生成——备份恢复校验依赖它）。
    """
    db.set_local_user_id(LOCAL_ID)
    row = await db.q_one("SELECT id FROM user WHERE id = :user_id")
    if row is None:
        async with db.tx():
            await db.execute(
                "INSERT INTO user (id, nickname, level, device_fp, created_at) "
                "VALUES (:user_id, '学习者', 1, :fp, :now)",
                {"fp": secrets.token_hex(16), "now": _utc_now()},
            )
    return LOCAL_ID


async def get_me() -> dict[str, Any]:
    row = await db.q_one(
        "SELECT id, nickname, level, created_at FROM user WHERE id = :user_id"
    )
    if row is None:  # lifespan 已建号；防御性落位（不吞错）
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND)
    return {
        "user_id": row["id"],
        "nickname": row["nickname"],
        "level": row["level"],
        "created_at": row["created_at"],
    }


async def patch_nickname(nickname: str) -> dict[str, Any]:
    async with db.tx():
        await db.execute(
            "UPDATE user SET nickname = :nick WHERE id = :user_id",
            {"nick": nickname},
        )
    return await get_me()


async def list_settings() -> list[dict[str, str]]:
    rows = await db.q(
        "SELECT key, value FROM user_setting "
        "WHERE user_id = :user_id AND deleted_at IS NULL ORDER BY key"
    )
    return [{"key": r["key"], "value": r["value"]} for r in rows]


async def put_setting(key: str, value: str) -> dict[str, str]:
    """仅白名单 key 可写（R8：业务参数不入此表，锁死项在 constants）。"""
    if key not in SETTING_WHITELIST:
        raise AppError(ErrorCode.SETTING_KEY_LOCKED)
    if key == "nickname":
        if not (1 <= len(value) <= NICKNAME_MAX):
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                details={"field": [f"value: 昵称长度须为 1~{NICKNAME_MAX} 字符"]},
            )
    elif key == "push_enabled":
        if value not in PUSH_ENABLED_VALUES:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                details={"field": ["value: push_enabled 仅接受 '1' 或 '0'"]},
            )
    now = _utc_now()
    async with db.tx():
        await db.execute(
            "INSERT INTO user_setting (user_id, key, value, created_at) "
            "VALUES (:user_id, :key, :value, :now) "
            "ON CONFLICT (user_id, key) DO UPDATE SET value = excluded.value",
            {"key": key, "value": value, "now": now},
        )
        if key == "nickname":
            # nickname 真源在 user 表（GET /me 渲染口径），同事务同步，避免双源漂移。
            await db.execute(
                "UPDATE user SET nickname = :nick WHERE id = :user_id",
                {"nick": value},
            )
    return {"key": key, "value": value}
