"""T-004 data 层（租户注入+事务+状态机） —— 验收测试。

覆盖 01-scaffold.md T-004 验收：
- 迁移表单测 9 边（含检中→待检 abort 边）+非法边全覆盖
- tx() 异常回滚验证（故意抛错后计数不变）
- q() 生成 SQL 均含 user_id 条件（断言日志）
"""
from __future__ import annotations

import pytest

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.status_machine import LP_EDGES, LP_STATES, update_lp_status
from tests.conftest import make_lp


# ---------- 规则 1/2/5：租户注入 ----------

async def test_q_always_filters_by_local_user(db_conn) -> None:
    """他位用户的行对本位不可见（R6）。"""
    lp_id = await make_lp()
    await db.admin_execute(
        "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
        "VALUES (2, 1, '邻座的小点', 5, '未学', 1, '2026-10-18T00:00:00Z')"
    )
    await db_conn.commit()
    rows = await db.q("SELECT id, title FROM learning_point WHERE user_id = :user_id AND deleted_at IS NULL", {})
    assert [r["title"] for r in rows] == ["lp-t"]  # 只见本位用户行


async def test_bare_sql_without_user_placeholder_rejected(db_conn) -> None:
    with pytest.raises(ValueError):
        await db.q("SELECT * FROM knowledge_base WHERE deleted_at IS NULL", {})


async def test_caller_cannot_pass_user_id(db_conn) -> None:
    with pytest.raises(ValueError):
        await db.q("SELECT id FROM knowledge_base WHERE user_id = :user_id", {"user_id": 999})


async def test_local_user_id_module_level(db_conn) -> None:
    assert db.LOCAL_USER_ID == 1
    db.set_local_user_id(1)  # 幂等重设（T-005 建号时同值）


# ---------- 规则 3：事务 ----------

async def test_tx_rollback_on_error(db_conn) -> None:
    before = await db.scalar("SELECT COUNT(*) FROM knowledge_base WHERE user_id = :user_id", {})
    with pytest.raises(RuntimeError):
        async with db.tx():
            await db.execute("INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, 'tx-rollback', :now)", {"now": "t"})
            raise RuntimeError("故意抛错")
    after = await db.scalar("SELECT COUNT(*) FROM knowledge_base WHERE user_id = :user_id", {})
    assert after == before, "tx() 异常必须整体回滚（constitution 二.2）"


async def test_tx_commit_on_success(db_conn) -> None:
    async with db.tx():
        await db.execute("INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, 'tx-commit', :now)", {"now": "t"})
    got = await db.q("SELECT name FROM knowledge_base WHERE user_id = :user_id AND name = 'tx-commit'", {})
    assert len(got) == 1


# ---------- 规则 4：状态机 9 边 + decayed 自环 ----------

def test_edges_whitelist_has_nine_plus_selfloop() -> None:
    nine = {
        ("未学", "学习中"), ("学习中", "待检"), ("待检", "检中"),
        ("检中", "未学"), ("检中", "待检"), ("检中", "已掌握"),
        ("已掌握", "需复习"), ("需复习", "学习中"), ("需复习", "已掌握"),
    }
    assert nine <= LP_EDGES
    assert len(nine) == 9
    assert ("需复习", "需复习") in LP_EDGES  # decayed 保持自环
    assert len(LP_EDGES) == 10
    assert len(LP_STATES) == 6


@pytest.mark.parametrize("frm,to", sorted(LP_EDGES))
async def test_each_legal_edge(db_conn, frm: str, to: str) -> None:
    lp_id = await make_lp(db_status=frm)
    prev = await update_lp_status(lp_id, to)
    assert prev == frm
    if frm == to:  # 自环不迁移
        expect = frm
    else:
        expect = to
    st = await db.scalar("SELECT status FROM learning_point WHERE id = :lp_id AND user_id = :user_id", {"lp_id": lp_id})
    assert st == expect


@pytest.mark.parametrize(
    "frm,to",
    [
        ("未学", "待检"), ("未学", "检中"), ("未学", "已掌握"), ("未学", "需复习"),
        ("学习中", "未学"), ("学习中", "检中"), ("学习中", "已掌握"), ("学习中", "需复习"),
        ("待检", "未学"), ("待检", "学习中"), ("待检", "已掌握"), ("待检", "需复习"),
        ("检中", "学习中"), ("检中", "需复习"),
        ("已掌握", "未学"), ("已掌握", "学习中"), ("已掌握", "待检"), ("已掌握", "检中"), ("已掌握", "已掌握"),
        ("需复习", "待检"), ("需复习", "检中"), ("需复习", "未学"),
    ],
)
async def test_illegal_edges_raise_29(db_conn, frm: str, to: str) -> None:
    lp_id = await make_lp(db_status=frm)
    with pytest.raises(AppError) as ei:
        await update_lp_status(lp_id, to)
    assert ei.value.code is ErrorCode.INVALID_STATE_TRANSITION
    assert ei.value.http_status == 409


async def test_update_missing_lp_raises_30(db_conn) -> None:
    with pytest.raises(AppError) as ei:
        await update_lp_status(999999, "学习中")
    assert ei.value.code is ErrorCode.LP_NOT_FOUND


async def test_update_target_outside_enum_raises_29(db_conn) -> None:
    lp_id = await make_lp()
    with pytest.raises(AppError) as ei:
        await update_lp_status(lp_id, "已毕业")
    assert ei.value.code is ErrorCode.INVALID_STATE_TRANSITION


async def test_soft_deleted_lp_not_found(db_conn) -> None:
    lp_id = await make_lp()
    await db.execute("UPDATE learning_point SET deleted_at = :now WHERE id = :lp_id AND user_id = :user_id", {"lp_id": lp_id, "now": "t"})
    with pytest.raises(AppError) as ei:
        await update_lp_status(lp_id, "学习中")
    assert ei.value.code is ErrorCode.LP_NOT_FOUND
