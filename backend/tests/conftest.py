"""共享异步测试夹具：空库迁移 + open_db + 本位用户(id=1) + user/kp/lp 基础行。"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.core import db
from app.core.migrate import run_migrations

NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture()
async def db_conn(tmp_path: Path):
    db_path = tmp_path / "test.db"
    run_migrations(db_path)
    conn = await db.open_db(db_path)
    db.set_local_user_id(1)
    await db.admin_execute(
        "INSERT INTO user (id, nickname, level, device_fp, created_at) VALUES (1,'学习者',1,'fp-test',?)",
        params=(NOW,),
    )
    await db.admin_execute(
        "INSERT INTO user (id, nickname, level, device_fp, created_at) VALUES (2,'邻座',1,'fp-other',?)",
        params=(NOW,),
    )
    await conn.commit()
    yield conn
    await db.close_db()


async def make_lp(db_status: str = "未学") -> int:
    """构造 knowledge_base→point→learning_point 链，返回 lp_id（本位用户）。

    kb 名携带随机尾巴：UNIQUE(user_id, name) 下同测试多次建链（如复习域多项
    并排用例）不塌；“kb-t” 前缀仍满足 test_t044_qa 的排除断言（!=判等不命中）。
    """
    import uuid

    name = f"kb-t-{uuid.uuid4().hex[:12]}"
    await db.execute("INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, :name, :now)", {"name": name, "now": NOW})
    kb = await db.q("SELECT id FROM knowledge_base WHERE user_id = :user_id ORDER BY id DESC LIMIT 1", {})
    await db.execute(
        "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) VALUES (:user_id, :kb, 'p', 's', 1, :now)",
        {"kb": kb[0]["id"], "now": NOW},
    )
    kp = await db.scalar("SELECT id FROM knowledge_point WHERE user_id = :user_id ORDER BY id DESC LIMIT 1", {})
    await db.execute(
        "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
        "VALUES (:user_id, :kp, 'lp-t', 5, :st, 1, :now)",
        {"kp": kp, "st": db_status, "now": NOW},
    )
    lp = await db.scalar("SELECT id FROM learning_point WHERE user_id = :user_id ORDER BY id DESC LIMIT 1", {})
    return lp
