"""T-031 知识库 CRUD 单测（03-knowledge-domain.md T-031 验收 4 条）。

- 同名建库→409 #12；软删后同名可再建（部分唯一索引 WHERE deleted_at IS NULL）。
- DELETE 缺 confirm→400 #39；confirm:true→204；未知库→404 #13。
- 级联软删断言：db 中 doc/kp/lp 的 deleted_at 非空（四层幂等由 T-037 系统补测补全）。
- 第 21 个库→400 #46（KB_ACTIVE_QUOTA=20）。
服务层直测 + TestClient 契约体形核验双口径。
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db
from app.core.errors import AppError
from app.modules.kbs import service as kbs_service

NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t031.db")
    with TestClient(main_mod.app) as c:
        yield c


def _count(client: TestClient, table: str) -> int:
    rows = client.portal.call(db.admin_q, f"SELECT COUNT(*) AS n FROM {table} WHERE user_id = 1", ())
    return rows[0]["n"]


# --------------------------------------------------------------------------- #
# 服务层直测：db_conn（异步）
# --------------------------------------------------------------------------- #
async def test_create_kb_ok_shape(db_conn):
    out = await kbs_service.create_kb("吉他入门", "从零到能弹唱")
    assert set(out) == {"kb_id", "name", "created_at"}
    assert out["name"] == "吉他入门"
    row = await db.q_one(
        "SELECT name, description FROM knowledge_base WHERE id = :kid AND user_id = :user_id",
        {"kid": out["kb_id"]},
    )
    assert row["description"] == "从零到能弹唱"


async def test_same_name_409_and_reset_after_soft_delete(db_conn):
    first = await kbs_service.create_kb("同名库", None)
    with pytest.raises(AppError) as ei:
        await kbs_service.create_kb("同名库", None)
    assert ei.value.code.name == "KB_NAME_EXISTS"  # #12
    await kbs_service.delete_kb(first["kb_id"], True)
    second = await kbs_service.create_kb("同名库", None)  # 软删后同名可再建
    assert second["kb_id"] != first["kb_id"]


async def test_kb_quota_20_code46(db_conn):
    from app.config.constants import KB_ACTIVE_QUOTA

    for i in range(KB_ACTIVE_QUOTA):
        await db.execute(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, :n, :now)",
            {"n": f"预置库{i:02d}", "now": NOW},
        )
    with pytest.raises(AppError) as ei:
        await kbs_service.create_kb("第21座", None)
    assert ei.value.code.name == "KB_LIMIT"  # #46
    assert ei.value.details["quota"] == KB_ACTIVE_QUOTA
    rows = await db.q("SELECT id FROM knowledge_base WHERE user_id = :user_id", {})
    assert len(rows) == KB_ACTIVE_QUOTA  # 拒绝不落库


async def test_delete_kb_cascades_soft_delete_idempotent(db_conn):
    kb = await kbs_service.create_kb("齐库", None)
    kid = kb["kb_id"]
    doc = await db.q_one(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
        "VALUES (:user_id, :kb, 'note', 'n1', '正文', 'ready', :now) RETURNING id",
        {"kb": kid, "now": NOW},
    )
    kp = await db.q_one(
        "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
        "VALUES (:user_id, :kb, 'k1', 's', 1, :now) RETURNING id",
        {"kb": kid, "now": NOW},
    )
    lp = await db.q_one(
        "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
        "VALUES (:user_id, :kp, 'l1', 5, '未学', 1, :now) RETURNING id",
        {"kp": kp["id"], "now": NOW},
    )
    await kbs_service.delete_kb(kid, True)

    for tid in (kid, doc["id"], kp["id"], lp["id"]):
        table = {kid: "knowledge_base", doc["id"]: "knowledge_doc", kp["id"]: "knowledge_point", lp["id"]: "learning_point"}[tid]
        rows = await db.q(f"SELECT deleted_at FROM {table} WHERE id = :tid AND user_id = :user_id", {"tid": tid})
        assert rows[0]["deleted_at"] is not None, f"{table} 未级联软删"

    # 幂等：重复执行级联函数 no-op（时间戳不覆盖、不抛错）；重复 DELETE 走 #13（软删后不可见）
    from app.core.cascade import cascade_soft_delete_kb

    await cascade_soft_delete_kb(kid)
    again = await db.q_one(
        "SELECT deleted_at FROM knowledge_base WHERE id = :kid AND user_id = :user_id", {"kid": kid}
    )
    assert again["deleted_at"] is not None


async def test_delete_requires_confirm_and_unknown_kb_404(db_conn):
    kb = await kbs_service.create_kb("确认库", None)
    with pytest.raises(AppError) as ei:
        await kbs_service.delete_kb(kb["kb_id"], False)
    assert ei.value.code.name == "CONFIRM_REQUIRED"  # #39
    rows = await db.q("SELECT deleted_at FROM knowledge_base WHERE id = :kid AND user_id = :user_id", {"kid": kb["kb_id"]})
    assert rows[0]["deleted_at"] is None  # 未确认不删

    with pytest.raises(AppError) as ei:
        await kbs_service.delete_kb(99999, True)
    assert ei.value.code.name == "KB_NOT_FOUND"  # #13


# --------------------------------------------------------------------------- #
# 路由契约面：TestClient（list 体形/exclude_none/204/全部码形态）
# --------------------------------------------------------------------------- #
def test_router_contract_faces(client: TestClient):
    r = client.post("/api/v1/kbs", json={"name": "契约库", "description": "说明"})
    assert r.status_code == 201
    assert set(r.json()) == {"kb_id", "name", "created_at"}
    kid = r.json()["kb_id"]

    client.post("/api/v1/kbs", json={"name": "无描述库"})
    items = client.get("/api/v1/kbs").json()["items"]
    assert len(items) == 2
    assert items[0] == {"kb_id": kid, "name": "契约库", "description": "说明", "doc_count": 0, "point_count": 0}
    assert set(items[1]) == {"kb_id", "name", "doc_count", "point_count"}  # description? 省略键（exclude_none）

    r = client.delete(f"/api/v1/kbs/{kid}")
    assert r.status_code == 400 and r.json()["code"] == "CONFIRM_REQUIRED"  # #39（body 缺失同归）
    r = client.request("DELETE", f"/api/v1/kbs/{kid}", json={"confirm": True})
    assert r.status_code == 204
    items = client.get("/api/v1/kbs").json()["items"]
    assert [i["name"] for i in items] == ["无描述库"]  # 软删后列表消失

    r = client.request("DELETE", f"/api/v1/kbs/{kid}", json={"confirm": True})
    assert r.status_code == 404 and r.json()["code"] == "KB_NOT_FOUND"  # #13（重复删=软删后不可见）

    r = client.get(f"/api/v1/kbs/{kid}")  # 契约无详情端点（规则 4）
    assert r.status_code == 404 and r.json()["code"] == "RESOURCE_NOT_FOUND"


def test_router_validation_code1(client: TestClient):
    r = client.post("/api/v1/kbs", json={"name": "", "description": None})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"  # #1
    r = client.post("/api/v1/kbs", json={"name": "长" * 51, "description": None})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    r = client.post("/api/v1/kbs", json={"name": "ok", "description": ""})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"  # description 1..200
