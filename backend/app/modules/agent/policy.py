"""agent policy（S4-B）：B 轨运行期读取口——policy_rule 有值用之，否则回落 constants。

- S0 修订 2 口径：B 轨键值的来源从 constants 编译期变为 policy_rule 运行期，
  **默认值=原 constants 值**（无登记行/值不可解析 → 回落 constants，行为不变）。
- 护栏承接：仍禁 env 读取、禁前端设置 UI、settings PUT 白名单不扩（判定面
  check_param_freeze 1/2/3/4 对 B 轨键同样成立——本文件不读 env）。
- 消费面（S4 切换首键）：monitoring hint 冷却 HINT_COOLDOWN_MS；其余 16 键 S5 承接。
"""
from __future__ import annotations

from typing import Any

from app.core import db


async def read_policy_str(key: str) -> str | None:
    """policy_rule active 行值（无行/空值 → None=调用方回落默认）。"""
    row = await db.q_one(
        "SELECT value FROM policy_rule WHERE user_id = :user_id AND key = :k "
        "AND deleted_at IS NULL LIMIT 1",
        {"k": key},
    )
    if row is None or row["value"] is None or str(row["value"]) == "":
        return None
    return str(row["value"])


async def read_policy_int(key: str, default: int) -> int:
    """B 轨 int 键运行期读值：登记值可解析 → 用之；否则 constants 默认。"""
    raw = await read_policy_str(key)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default
