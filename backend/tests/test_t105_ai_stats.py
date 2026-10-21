"""T-105 运维统计端点联用例（10-dataops-domain.md T-105 验收 1~2）。

- mock 10 调用（8 成 2 失败、diagnose ×6 + qa ×4）→ 聚合值逐项对照契约键
  {window_days, calls, success_rate, p95_latency_ms, tokens_total, by_purpose,
  top_error_codes}——B17：非旧 {purpose,calls,ok,err,p50_ms,tokens_out} 五元组。
- p95=ceil(0.95n)-1 上界样本：10 样本 100..1000 → 1000（全样本含 ok=0 行）。
- days=31/abc/0/-1 → 422 #1 details.field=days；缺省 → window_days=7。
- 空窗零值结构 + 31 天前行不入窗（窗口过滤面）。
- 响应敏感面负断言（无 model/backend/api_key/user_id）——admin 路径恰 §12。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.modules.admin.router import router as admin_router


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t105.db")
    import app.jobs.queue as queue_mod

    async def _no_claim(limit: int = 2):
        return []

    monkeypatch.setattr(queue_mod, "claim", _no_claim)
    with TestClient(main_mod.app) as c:
        yield c


def _iso(offset_s: int = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=offset_s)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


async def _seed_stats_flow() -> None:
    from app.core import db

    await db.admin_execute("DELETE FROM ai_call_log")
    sql = (
        "INSERT INTO ai_call_log (user_id, purpose, model, backend, latency_ms, "
        "tokens_in, tokens_out, ok, error_code, created_at) "
        "VALUES (1, ?, 'm', 'cloud', ?, ?, ?, ?, ?, ?)"
    )
    for i, lat in enumerate(range(100, 1100, 100)):
        purpose = "diagnose" if i < 6 else "qa"
        failed = i in (5, 9)
        err = "AI_TIMEOUT" if i == 5 else ("AI_UNAVAILABLE" if i == 9 else None)
        await db.admin_execute(sql, (purpose, lat, 10 + i * 10, 20 + i * 20,
                                     0 if failed else 1, err, _iso()))


async def _seed_stale_flow() -> None:  # 唯一一行=31 天前：空窗口径 + 过期不入窗
    from app.core import db

    await db.admin_execute("DELETE FROM ai_call_log")
    await db.admin_execute(
        "INSERT INTO ai_call_log (user_id, purpose, model, backend, ok, created_at) "
        "VALUES (1, 'diagnose', 'm', 'cloud', 1, ?)",
        (_iso(-31 * 24 * 3600),),
    )


async def _table_empty_flow() -> None:
    from app.core import db

    await db.admin_execute("DELETE FROM ai_call_log")


def test_stats_aggregates_contract_keys(client: TestClient) -> None:  # noqa: ARG001
    client.portal.call(_seed_stats_flow)
    resp = client.get("/api/v1/admin/ai-stats")
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()

    assert sorted(body) == [
        "by_purpose", "calls", "p95_latency_ms", "success_rate", "tokens_total",
        "top_error_codes", "window_days",
    ]
    assert body["window_days"] == 7
    assert body["calls"] == 10
    assert body["success_rate"] == 0.8
    assert body["p95_latency_ms"] == 1000
    assert body["tokens_total"] == 1650

    bp = body["by_purpose"]
    assert [p["purpose"] for p in bp] == ["diagnose", "qa"]
    assert all(sorted(p) == ["calls", "p95_latency_ms", "purpose", "success_rate"] for p in bp)
    assert bp[0] == {"purpose": "diagnose", "calls": 6, "success_rate": 0.8333333333333334,
                     "p95_latency_ms": 600}
    assert bp[1] == {"purpose": "qa", "calls": 4, "success_rate": 0.75, "p95_latency_ms": 1000}

    ec = body["top_error_codes"]
    assert ec == [{"code": "AI_TIMEOUT", "count": 1}, {"code": "AI_UNAVAILABLE", "count": 1}]
    assert all(sorted(e) == ["code", "count"] for e in ec)

    blob = json.dumps(body)
    for forbidden in ("model", "backend", "api_key", "sk-", "prompt", "user_id"):
        assert forbidden not in blob  # 敏感面零出现（rule 2）


def test_stats_days_gate_and_default(client: TestClient) -> None:  # noqa: ARG001
    client.portal.call(_seed_stats_flow)
    for bad in ("31", "abc", "0", "-1", ""):
        resp = client.get("/api/v1/admin/ai-stats", params={"days": bad})
        assert resp.status_code == 422, (bad, resp.text)
        body = resp.json()
        assert body["code"] == "VALIDATION_ERROR"
        assert body["details"] == {"field": "days"}

    resp = client.get("/api/v1/admin/ai-stats", params={"days": "1"})
    assert resp.status_code == 200 and resp.json()["window_days"] == 1
    resp = client.get("/api/v1/admin/ai-stats", params={"days": "30"})
    assert resp.status_code == 200 and resp.json()["window_days"] == 30


def test_stats_empty_window_and_stale_row(client: TestClient) -> None:  # noqa: ARG001
    client.portal.call(_seed_stats_flow)
    first = client.get("/api/v1/admin/ai-stats", params={"days": "7"}).json()
    assert first["calls"] == 10

    client.portal.call(_seed_stale_flow)
    body = client.get("/api/v1/admin/ai-stats", params={"days": "7"}).json()
    assert body["calls"] == 0  # 31 天前行不入 7 日窗
    assert body["success_rate"] == 0.0
    assert body["p95_latency_ms"] == 0
    assert body["tokens_total"] == 0
    assert body["by_purpose"] == []
    assert body["top_error_codes"] == []  # 空窗=零值结构（不报错）

    stale = client.get("/api/v1/admin/ai-stats", params={"days": "30"}).json()
    assert stale["calls"] == 0  # 「30 日窗」语义=now-30d 起；31 天前仍不入


def test_stats_router_face(client: TestClient) -> None:  # noqa: ARG001
    paths = sorted(r.path for r in admin_router.routes)
    assert paths == ["/admin/ai-stats", "/admin/health"]  # 契约 §12 恰两端点（T-106 全面收齐）
