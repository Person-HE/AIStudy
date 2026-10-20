"""T-037 知识域数据完整性（03-knowledge-domain.md T-037）。

口径登记：任务规则 1 所列 learning_point.kb_id / learning_point.parent_id 两列在
T-003 权威 DDL（migrations/0001_init.sql，23 表）中不存在——学习点挂靠经
learning_point.kp_id → knowledge_point.kb_id 间接链，非横向 kb_id/parent_id。
本测试以真实 DDL 的 RESTRICT 型（NO ACTION+foreign_keys=ON，被引用即拒）语义为准：

1. FK 物理删被拒：kb 被 kp/doc 引用、kp 被 lp 引用、lp 被 checklist_item_lp 引用，均 IntegrityError。
2. 无引用时物理删放行（防线不误伤）。
3. cascade_soft_delete_kb（T-031 调用）：三层 kb→kp→lp（+doc 同库域）软删幂等——
   重复调用第二次 no-op（不覆盖原 deleted_at 时间戳）。
4. 恢复逆操作复用本文件幂等语义（T-103 dataops 域承担，此处不越界加戏）。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import aiosqlite
import pytest

from app.core import db
from app.core.cascade import cascade_soft_delete_kb
from tests.conftest import NOW


def _monday() -> str:
    """NOW 所在周的周一（CHECK：plan.week_start 必为周一——直接用 NOW 在非周一会炸）。"""
    base = datetime.strptime(NOW[:10], "%Y-%m-%d")
    return (base - timedelta(days=base.weekday())).strftime("%Y-%m-%d")


async def _mk_kb() -> int:
    await db.execute(
        "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, :n, :now)",
        {"n": "完整库", "now": NOW},
    )
    kb = await db.scalar("SELECT id FROM knowledge_base WHERE user_id = :user_id ORDER BY id DESC", {})
    return int(kb)


async def _mk_chain(kb: int) -> tuple[int, int]:
    """kb → kp → lp 三层链，返回 (kp_id, lp_id)。"""
    await db.execute(
        "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
        "VALUES (:user_id, :kb, 'kp', '', 1, :now)",
        {"kb": kb, "now": NOW},
    )
    kp = await db.scalar("SELECT id FROM knowledge_point WHERE user_id = :user_id ORDER BY id DESC", {})
    await db.execute(
        "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
        "VALUES (:user_id, :kp, 'lp', 5, '未学', 1, :now)",
        {"kp": kp, "now": NOW},
    )
    lp = await db.scalar("SELECT id FROM learning_point WHERE user_id = :user_id ORDER BY id DESC", {})
    return int(kp), int(lp)


async def _mk_checklist_link(lp: int) -> None:
    """goal→path→plan→checklist_item→checklist_item_lp 引用 lp（校验 LP 侧 RESTRICT）。"""
    goal = await db.q_one("SELECT id FROM goal WHERE user_id = :user_id LIMIT 1", {})
    if goal is None:
        await db.execute(
            "INSERT INTO goal (user_id, description, status, created_at) "
            "VALUES (:user_id, 'g', 'active', :now)",
            {"now": NOW},
        )
        goal_id = await db.scalar(
            "SELECT id FROM goal WHERE user_id = :user_id ORDER BY id DESC", {}
        )
    else:
        goal_id = goal["id"]
    await db.execute(
        "INSERT INTO learning_path (user_id, goal_id, kp_order, created_at) "
        "VALUES (:user_id, :gid, '[]', :now)",
        {"gid": goal_id, "now": NOW},
    )
    path_id = await db.scalar(
        "SELECT id FROM learning_path WHERE user_id = :user_id ORDER BY id DESC", {}
    )
    plan = await db.q_one("SELECT id FROM plan WHERE user_id = :user_id LIMIT 1", {})
    if plan is None:
        await db.execute(
            "INSERT INTO plan (user_id, path_id, week_start, created_at) "
            "VALUES (:user_id, :pid, :wk, :now)",
            {"pid": path_id, "wk": _monday(), "now": NOW},
        )
        plan_id = await db.scalar("SELECT id FROM plan WHERE user_id = :user_id ORDER BY id DESC", {})
    else:
        plan_id = plan["id"]
    await db.execute(
        "INSERT INTO checklist_item (user_id, plan_id, date, done, created_at) "
        "VALUES (:user_id, :pl, :d, 0, :now)",
        {"pl": plan_id, "d": NOW[:10], "now": NOW},
    )
    item = await db.scalar(
        "SELECT id FROM checklist_item WHERE user_id = :user_id ORDER BY id DESC", {}
    )
    await db.execute(
        "INSERT INTO checklist_item_lp (user_id, checklist_item_id, learning_point_id, order_index) "
        "VALUES (:user_id, :it, :lp, 1)",
        {"it": item, "lp": lp},
    )


# --------------------------------------------------------------------------- #
# 规则 2 / 验收 1：FK 物理删被拒
# --------------------------------------------------------------------------- #
async def test_fk_physical_delete_kb_with_points_rejected(db_conn):
    kb = await _mk_kb()
    await _mk_chain(kb)
    with pytest.raises(aiosqlite.IntegrityError):
        await db.admin_execute("DELETE FROM knowledge_base WHERE id = ?", params=(kb,))


async def test_fk_physical_delete_kp_with_lp_rejected(db_conn):
    kb = await _mk_kb()
    kp, _lp = await _mk_chain(kb)
    with pytest.raises(aiosqlite.IntegrityError):
        await db.admin_execute("DELETE FROM knowledge_point WHERE id = ?", params=(kp,))


async def test_fk_physical_delete_lp_with_checklist_link_rejected(db_conn):
    kb = await _mk_kb()
    _kp, lp = await _mk_chain(kb)
    await _mk_checklist_link(lp)
    with pytest.raises(aiosqlite.IntegrityError):
        await db.admin_execute("DELETE FROM learning_point WHERE id = ?", params=(lp,))


async def test_fk_physical_delete_allowed_when_no_references(db_conn):
    kb = await _mk_kb()
    await db.admin_execute("DELETE FROM knowledge_base WHERE id = ?", params=(kb,))
    row = await db.q_one(
        "SELECT id FROM knowledge_base WHERE id = :kid AND user_id = :user_id", {"kid": kb}
    )
    assert row is None


# --------------------------------------------------------------------------- #
# 规则 3 / 验收 2：三层软删幂等
# --------------------------------------------------------------------------- #
async def test_cascade_three_layers_marks_all_once(db_conn):
    kb = await _mk_kb()
    kp, lp = await _mk_chain(kb)
    ts = "2026-01-02T03:04:05Z"
    await cascade_soft_delete_kb(kb, ts=ts)

    kb_row = await db.q_one(
        "SELECT deleted_at FROM knowledge_base WHERE id = :kid AND user_id = :user_id",
        {"kid": kb},
    )
    kp_row = await db.q_one(
        "SELECT deleted_at FROM knowledge_point WHERE id = :kid AND user_id = :user_id",
        {"kid": kp},
    )
    lp_row = await db.q_one(
        "SELECT deleted_at FROM learning_point WHERE id = :kid AND user_id = :user_id",
        {"kid": lp},
    )
    assert kb_row["deleted_at"] == ts
    assert kp_row["deleted_at"] == ts
    assert lp_row["deleted_at"] == ts


async def test_cascade_repeat_is_noop_preserving_timestamps(db_conn):
    kb = await _mk_kb()
    kp, lp = await _mk_chain(kb)
    ts = "2026-01-02T03:04:05Z"
    later = "2026-02-02T00:00:00Z"

    await cascade_soft_delete_kb(kb, ts=ts)
    await cascade_soft_delete_kb(kb, ts=later)  # 重复恢复/重删路径：不得覆盖原时间戳

    for tbl, ident in (("knowledge_base", kb), ("knowledge_point", kp), ("learning_point", lp)):
        row = await db.q_one(
            f"SELECT deleted_at FROM {tbl} WHERE id = :kid AND user_id = :user_id",
            {"kid": ident},  # noqa: S608 — 表名内置于本文件常量，非外部输入
        )
        assert row["deleted_at"] == ts, f"{tbl} 幂等被破坏"


async def test_cascade_idempotent_under_soft_deleted_rows_visible_free(db_conn):
    """软删后 list 层不再可见（对齐 T-031 删除后的口径，恢复前波及面锁死）。"""
    kb = await _mk_kb()
    await _mk_chain(kb)
    await cascade_soft_delete_kb(kb)
    from app.modules.kbs import service as kbs_service

    assert await kbs_service.list_kbs() == []
    with pytest.raises(Exception):
        await kbs_service.get_kp_detail(424242, 1)
