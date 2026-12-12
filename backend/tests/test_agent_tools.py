"""S3 agent 工具空间单测（tools 注册表 + 复检池化钩子）。

覆盖：
- 注册表面：TOOLS 三档齐备；自动档执行体守卫（非 auto 键 raise）。
- exec_notify_tool：inapp 通知落库 + biz_ref 绑提案 id；非自动档/未知键拒绝。
- exec_policy_upsert：track='B' upsert；非 policy: 前缀拒绝；二次 upsert 不增生。
- on_check_complete 钩子（seed_recheck_pool）：not_mastered → item_pool 引用形入池
  （零正文）+ adaptation_log executed=1；mastered 跳过；同 lp 重复幂等；钩子幂等注册。
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from app.core import db
from app.modules.agent import tools as agent_tools


async def _log_rows() -> list[dict[str, Any]]:
    return await db.admin_q("SELECT * FROM adaptation_log WHERE user_id = 1 ORDER BY id")


async def _pool_rows() -> list[dict[str, Any]]:
    return await db.admin_q("SELECT kind, payload, tags FROM item_pool WHERE user_id = 1")


# --------------------------------------------------------------------------- #
# 注册表 + 执行体守卫
# --------------------------------------------------------------------------- #


def test_tools_registry_three_tiers():
    autonomies = {t.autonomy for t in agent_tools.TOOLS.values()}
    assert autonomies == {"auto", "confirm", "forbidden"}
    forbidden = [t for t in agent_tools.TOOLS.values() if t.autonomy == "forbidden"]
    assert len(forbidden) == 1  # wipe_data：永不可调示意位


async def test_exec_notify_tool_rejects_non_auto(db_conn):
    with pytest.raises(ValueError, match="禁止档"):
        await agent_tools.exec_notify_tool("wipe_data", 1)
    with pytest.raises(ValueError):
        await agent_tools.exec_notify_tool("no_such_tool", 1)


async def test_exec_notify_tool_writes_inapp(db_conn):
    nid = await agent_tools.exec_notify_tool("notify_break", 42)
    assert nid is not None
    rows = await db.admin_q("SELECT channel, title, biz_ref FROM notification WHERE user_id = 1")
    assert len(rows) == 1
    assert rows[0]["channel"] == "inapp"
    assert json.loads(rows[0]["biz_ref"]) == {"type": "agent", "id": 42}


async def test_exec_policy_upsert_rejects_non_policy_key(db_conn):
    with pytest.raises(ValueError, match="非 policy 键"):
        await agent_tools.exec_policy_upsert("action:suggest_break", "1")
    with pytest.raises(ValueError):
        await agent_tools.exec_policy_upsert("policy:BADGE_RULES", "x")  # A 轨键不可借道


async def test_exec_policy_upsert_idempotent_row(db_conn):
    await agent_tools.exec_policy_upsert("policy:HINT_COOLDOWN_MS", "600000")
    await agent_tools.exec_policy_upsert("policy:HINT_COOLDOWN_MS", "720000")
    rows = await db.admin_q("SELECT key, value, track FROM policy_rule WHERE user_id = 1")
    assert len(rows) == 1  # unique(user,key) active → upsert 不增生
    assert rows[0]["value"] == "720000" and rows[0]["track"] == "B"


# --------------------------------------------------------------------------- #
# 复检池化钩子（seed_recheck_pool）
# --------------------------------------------------------------------------- #


async def test_hook_not_mastered_seeds_pool_with_log(db_conn):
    await agent_tools.on_check_complete({"check_id": 1, "lp_id": 7, "result": "not_mastered"})
    pool = await _pool_rows()
    assert len(pool) == 1
    assert pool[0]["kind"] == "quiz_recheck"
    assert json.loads(pool[0]["payload"]) == {"lp_id": 7}  # 引用形，零正文
    assert json.loads(pool[0]["tags"]) == [7]
    logs = await _log_rows()
    assert len(logs) == 1
    assert logs[0]["key_name"] == "tool:seed_recheck_pool"
    assert logs[0]["executed"] == 1 and logs[0]["autonomy_level"] == "auto"


async def test_hook_mastered_no_seed(db_conn):
    await agent_tools.on_check_complete({"check_id": 1, "lp_id": 7, "result": "mastered"})
    assert await _pool_rows() == [] and await _log_rows() == []


async def test_hook_same_lp_idempotent(db_conn):
    """同 lp 重复检不过 → 池内已有 active 项即跳过（不刷池）。"""
    for cid in (1, 2, 3):
        await agent_tools.on_check_complete({"check_id": cid, "lp_id": 7, "result": "not_mastered"})
    assert len(await _pool_rows()) == 1
    assert len(await _log_rows()) == 1


async def test_hook_different_lp_both_seeded(db_conn):
    await agent_tools.on_check_complete({"check_id": 1, "lp_id": 7, "result": "not_mastered"})
    await agent_tools.on_check_complete({"check_id": 2, "lp_id": 9, "result": "not_mastered"})
    assert len(await _pool_rows()) == 2


def test_hook_registered_once():
    """钩子订阅面：records（T-061 检完成账）+ agent（S3 复检池化）各注册一次。"""
    from app.core import hooks

    names = [fn.__name__ for fn in hooks._CHECK_COMPLETE_HOOKS]
    assert names.count("on_check_complete") == 2  # records/agent 两订阅同名
    assert any(
        getattr(fn, "__module__", "") == "app.modules.agent.tools"
        for fn in hooks._CHECK_COMPLETE_HOOKS
    )
