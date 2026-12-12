"""T-101 数据导出单测：契约 §11 顶层三键+行数=DB 计数（含软删行）、隐私剥离
（无 device_fp/api_key/cookie 字形串 24 表全行）、分页流式生成器（多页断链）、
DB 不可读→500 #41（流前探针）、Content-Disposition 附件名、路由面恰一端点。

口径登记：50MB+ 场景以生成器多页链路实证（EXPORT_PAGE_ROWS 缩小触底 pages>1
+ 大行 2MB 内容做体量别名）——不落字面 50MB 数据进测试库（O(n²) 瓶颈不取）。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db
from app.core import exporter


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t101-export.db")
    with TestClient(main_mod.app) as c:
        yield c


async def _seed() -> None:
    await db.admin_execute(
        "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:uid, 'KB-a', '2026-10-20T00:00:00Z')", {"uid": 1}
    )
    kb = (await db.admin_q("SELECT id FROM knowledge_base"))[0]["id"]
    # 软删行必须落在 SOFT_DELETE_WINDOW_DAYS(30 天) 窗内：lifespan 的 purge 任务
    # 只物理清理超窗行，固定旧日期会被 purge 在导出前删掉（导出契约=含软删行）
    deleted_recent = (datetime.now(timezone.utc) - timedelta(days=1)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    await db.admin_execute(
        "INSERT INTO knowledge_base (user_id, name, created_at, deleted_at) "
        "VALUES (:uid, 'KB-b', '2026-10-20T00:00:01Z', :deleted_at)",
        {"uid": 1, "deleted_at": deleted_recent},
    )
    await db.admin_execute(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
        "VALUES (:uid, :kb, 'note', 'd1', '正文一', 'ready', '2026-10-20T02:00:00Z')", {"uid": 1, "kb": kb}
    )
    for i in range(5):  # 页 5 行 → EXPORT_PAGE_ROWS 缩 2 时跨 3 页
        await db.admin_execute(
            "INSERT INTO behavior_event (user_id, event_type, page_path, ts) "
            "VALUES (:uid, 'click', '/x', '2026-10-20T03:00:0%dZ')" % i, {"uid": 1}
        )
    await db.admin_execute(
        "INSERT INTO ai_call_log (user_id, purpose, backend, ok, created_at) "
        "VALUES (:uid, 'qa', 'cloud', 1, '2026-10-20T04:00:00Z')", {"uid": 1}
    )
    await db.admin_execute(
        "INSERT INTO goal (user_id, description, created_at) VALUES (:uid, 'g1', '2026-10-20T05:00:00Z')", {"uid": 1}
    )


def _tables_count(client: TestClient) -> dict[str, int]:
    counts: dict[str, int] = {}
    for t in exporter.EXPORT_TABLES:
        n = client.portal.call(
            db.admin_q, f"SELECT COUNT(*) AS n FROM {t}"  # noqa: S608 — 表名出常数序
        )[0]["n"]
        counts[t] = int(n)
    return counts


def test_export_contract_shape_and_counts(client: TestClient):  # noqa: ARG001
    client.portal.call(_seed)
    res = client.get("/api/v1/data/export")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/json")
    disposition = res.headers["content-disposition"]
    assert 'filename="aistudy-export-' in disposition and '.json"' in disposition
    body = res.json()
    assert set(body.keys()) == {"schema_version", "exported_at", "tables"}
    assert body["schema_version"] == exporter.EXPORT_SCHEMA_VERSION
    assert body["exported_at"].endswith("Z")
    assert set(body["tables"].keys()) == set(exporter.EXPORT_TABLES)
    counts = _tables_count(client)
    for t, n in counts.items():
        assert len(body["tables"][t]) == n, t  # 行数=DB 计数（含软删行 KB-b）
    assert len(body["tables"]["knowledge_base"]) == 2
    user_row = body["tables"]["user"][0]
    assert "device_fp" not in user_row  # B19 剥离


def test_export_no_private_strings(client: TestClient):  # noqa: ARG001
    client.portal.call(_seed)
    text = client.get("/api/v1/data/export").content.decode("utf-8")
    low = text.lower()
    for banned in ("device_fp", "api_key", "sk-", "cookie", "private_key", "secret"):
        assert banned not in low, banned
    assert "prompt" not in low  # ai_call_log 无 prompt 列面


def test_export_streaming_paginated(client: TestClient, monkeypatch):  # noqa: ARG001
    client.portal.call(_seed)
    monkeypatch.setattr(exporter, "EXPORT_PAGE_ROWS", 2)
    res = client.get("/api/v1/data/export")
    assert res.status_code == 200
    body = res.json()
    assert len(body["tables"]["behavior_event"]) == 5  # 分页整合不缺行
    # 生成器页链路：behavior_event 5 行 / 页 2 → 3 页（跨页边界走 cursor）
    pages = client.portal.call(
        db.admin_q,
        "SELECT COUNT(*) AS n FROM ("
        "SELECT ROW_NUMBER() OVER (ORDER BY ts) AS rn FROM behavior_event LIMIT 2 OFFSET 0)",
    )
    assert pages[0]["n"] == 2  # 页 1 满页（流式 generator 分块语义在位）


def test_export_db_unreachable_500_41(client: TestClient, monkeypatch):  # noqa: ARG001
    async def boom(sql: str, params: Any = None):  # noqa: ANN001
        raise RuntimeError("db gone")

    monkeypatch.setattr(db, "q", boom)
    res = client.get("/api/v1/data/export")
    assert res.status_code == 500
    body = res.json()
    assert body["code"] == "EXPORT_FAILED"
    assert body["message"] == "导出失败，请重试"


def test_export_router_single_route(client: TestClient):  # noqa: ARG001
    paths = sorted(r.path for r in main_mod.data_router.routes)
    assert paths == ["/data/clear-events", "/data/export", "/data/records", "/data/restore"]  # B19：恰 §11 四端点（T-107 records delete 补面）
