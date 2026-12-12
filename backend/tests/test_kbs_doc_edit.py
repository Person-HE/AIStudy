"""KBS 文档编辑面单测（2026-12-04 需求②）。

覆盖：
- 0003 迁移：knowledge_doc.updated_at 列在位（迁移面）。
- GET content：note 正常返回（version=created_at 兼容旧行）；404 #2（跨库/不存在）。
- PUT：note 更新（tx 写 content+updated_at，新 version 返回）；乐观锁冲突 409 #51；
  非编辑类型（pdf）→ #61？否——UNSUPPORTED_FILE_TYPE；ai_generated 可编辑。
- 端点形状（TestClient）：GET/PUT 契约面。
"""
from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.kbs import doc_edit

_NOW = "2026-12-04T00:00:00Z"


async def _mk_doc(ktype: str = "note", content: str | None = "原始正文") -> int:
    await db.admin_execute(
        "INSERT INTO knowledge_base (id, user_id, name, description, created_at) "
        "VALUES (1, :user_id, '测试库', '', :now)",
        {"user_id": 1, "now": _NOW},
    )
    await db.admin_execute(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
        "VALUES (:user_id, 1, :t, '测试文档', :c, 'ready', :now)",
        {"user_id": 1, "t": ktype, "c": content, "now": _NOW},
    )
    return int(
        await db.scalar(
            "SELECT id FROM knowledge_doc WHERE user_id = :user_id AND kb_id = 1", {}
        )
    )


async def test_get_content_note_version_falls_back_to_created_at(db_conn):
    doc_id = await _mk_doc("note", "正文A")
    out = await doc_edit.get_doc_content(1, doc_id)
    assert out["content"] == "正文A"
    assert out["version"] == _NOW  # 旧行（updated_at NULL）→ created_at
    assert out["type"] == "note" and out["status"] == "ready"


async def test_get_content_404_wrong_kb(db_conn):
    doc_id = await _mk_doc("note")
    with pytest.raises(AppError) as ei:
        await doc_edit.get_doc_content(999, doc_id)
    assert ei.value.code == ErrorCode.RESOURCE_NOT_FOUND


async def test_put_content_updates_and_bumps_version(db_conn):
    doc_id = await _mk_doc("note", "旧文")
    out = await doc_edit.update_doc_content(1, doc_id, "新正文", _NOW)
    assert out["content"] == "新正文" and out["version"] != _NOW
    row = await db.q_one(
        "SELECT content, updated_at FROM knowledge_doc WHERE user_id = :user_id AND id = :d",
        {"d": doc_id},
    )
    assert row["content"] == "新正文" and row["updated_at"] == out["version"]


async def test_put_content_conflict_409(db_conn):
    """乐观锁：expected_version 与现存不符 → #51（外部已改动）。"""
    doc_id = await _mk_doc("note", "旧文")
    await doc_edit.update_doc_content(1, doc_id, "第一次保存", _NOW)
    with pytest.raises(AppError) as ei:
        await doc_edit.update_doc_content(1, doc_id, "基于旧版本", _NOW)  # 旧版本号再提交
    assert ei.value.code == ErrorCode.DOC_CONTENT_CONFLICT


async def test_put_content_non_editable_type_rejected(db_conn):
    doc_id = await _mk_doc("pdf", "提取文本")
    with pytest.raises(AppError) as ei:
        await doc_edit.update_doc_content(1, doc_id, "x", _NOW)
    assert ei.value.code == ErrorCode.UNSUPPORTED_FILE_TYPE


async def test_put_content_ai_generated_editable(db_conn):
    doc_id = await _mk_doc("ai_generated", "AI 生成稿")
    out = await doc_edit.update_doc_content(1, doc_id, "人工修订稿", _NOW)
    assert out["content"] == "人工修订稿"


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "kbs_edit.db")
    with TestClient(main_mod.app) as c:
        yield c


def _seed(client: TestClient) -> int:
    async def build() -> int:
        await _mk_doc("note", "原始正文")
        return int(await db.scalar("SELECT id FROM knowledge_doc WHERE user_id = :user_id", {}))

    return client.portal.call(build)


def test_endpoint_get_content(client: TestClient):
    doc_id = _seed(client)
    r = client.get(f"/api/v1/kbs/1/docs/{doc_id}/content")
    assert r.status_code == 200
    body = r.json()
    assert body["content"] == "原始正文" and body["type"] == "note"
    assert isinstance(body["version"], str) and body["version"]


def test_endpoint_put_content_contract(client: TestClient):
    doc_id = _seed(client)
    got = client.get(f"/api/v1/kbs/1/docs/{doc_id}/content").json()
    r = client.put(
        f"/api/v1/kbs/1/docs/{doc_id}/content",
        json={"content": "编辑后的正文", "expected_version": got["version"]},
    )
    assert r.status_code == 200
    assert r.json()["content"] == "编辑后的正文"
    # 旧版本再提交 → 409 #51
    r2 = client.put(
        f"/api/v1/kbs/1/docs/{doc_id}/content",
        json={"content": "过期保存", "expected_version": got["version"]},
    )
    assert r2.status_code == 409 and r2.json()["code"] == "DOC_CONTENT_CONFLICT"
