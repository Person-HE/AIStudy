"""T-083 监测参数只读下发单测（08-monitoring-domain.md；契约 §9、R8 冻结）。

映射表（任务→用例落点）：
- 验收 1：返回值与常量表逐键相等（idle_ms=IDLE_MS、strong_ms=STRONG_MS、
  hint_cooldown_ms=HINT_COOLDOWN_MS、adjustable=False、last_event_at 无事件→null）。
- last_event_at：events/batch 上报 2 条 → status 返回最大归一 ts；上报后值变化。
- 验收 2（路由表断言）：/monitoring/status 仅 GET 方法（无 PUT/POST 写路由；
  POST 尝试→405）；PUT 尝试→405（前端无设置 UI 的服务端根保证）。
- 验收 3：settings 键白名单无监测类 key（GET /settings 项 ⊆ {nickname,push_enabled}，
  且不含 idle_ms/strong_ms/hint_cooldown_ms——T-001/T-005 白名单锁定复核）。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from fastapi.testclient import TestClient

import app.main as main_mod
from app.config import constants as C
from app.core import db

_ISO = "%Y-%m-%dT%H:%M:%SZ"


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t083.db")
    with TestClient(main_mod.app) as c:
        yield c


def test_status_values_match_constants(client: TestClient):
    r = client.get("/api/v1/monitoring/status")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"last_event_at", "thresholds", "hint_cooldown_ms", "adjustable"}
    assert body["thresholds"] == {"idle_ms": C.IDLE_MS, "strong_ms": C.STRONG_MS}
    assert body["hint_cooldown_ms"] == C.HINT_COOLDOWN_MS  # 600000（ops §2 冻结）
    assert body["adjustable"] is False  # R8：不可调
    assert body["last_event_at"] is None  # 无事件流水→null


def _ev(etype: str, ts: str, meta: dict[str, Any]) -> dict[str, Any]:
    return {"event_type": etype, "page_path": "/learn/1", "ts": ts, "meta": meta}


_NORM_CACHE: dict[str, str] = {}


def _norm(ts_raw: str) -> str:
    """与 T-081 服务端同规则归一（ISO→UTC Z）；断言上游锚不越界跑偏。"""
    if ts_raw not in _NORM_CACHE:
        dt = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
        _NORM_CACHE[ts_raw] = dt.strftime(_ISO)
    return _NORM_CACHE[ts_raw]


def test_last_event_at_tracks_max_ts(client: TestClient):
    from datetime import datetime, timedelta, timezone

    base = datetime.now(timezone.utc) - timedelta(seconds=120)
    t_early = base.strftime(_ISO)
    t_late = (base + timedelta(seconds=60)).strftime(_ISO)
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("dwell", t_early, {"duration_ms": 5}),
                         _ev("dwell", t_late, {"duration_ms": 6})],
              "batch_id": "b-status-1"},
    )
    assert r.status_code == 202 and r.json()["accepted"] == 2

    r2 = client.get("/api/v1/monitoring/status")
    body = r2.json()
    assert body["last_event_at"] == _norm(t_late)  # MAX(ts)（归一 Z 后字符串序=时序）

    async def max_ts() -> Any:
        return await db.scalar(
            "SELECT MAX(ts) FROM behavior_event WHERE user_id = :user_id", {}
        )

    assert body["last_event_at"] == client.portal.call(max_ts)


def test_status_route_get_only(client: TestClient):
    """验收 2：路由表断言——status 仅 GET；PUT/POST 无挂点（405）。"""
    # fastapi 0.162+ include_router 走 _IncludedRouter 惰性包装，app.router.routes
    # 不再平铺 APIRoute → 用官方展平 API iter_route_contexts 内省（断言语义不变）
    paths = [
        (ctx.path, ctx.methods)
        for ctx in iter_route_contexts(main_mod.app.router.routes)
        if isinstance(ctx.original_route, APIRoute)
        and ctx.path is not None
        and ctx.path.endswith("/monitoring/status")
    ]
    assert paths == [("/api/v1/monitoring/status", {"GET"})]
    assert client.put("/api/v1/monitoring/status", json={}).status_code == 405
    assert client.post("/api/v1/monitoring/status", json={}).status_code == 405


def test_settings_whitelist_has_no_monitor_keys(client: TestClient):
    """验收 3：settings 表无监测类 key（白名单仅 nickname/push_enabled）。"""
    r = client.get("/api/v1/settings")
    assert r.status_code == 200
    items = r.json()["items"]
    keys = {item["key"] for item in items}
    assert keys <= {"nickname", "push_enabled"}
    for monitor_key in ("idle_ms", "strong_ms", "hint_cooldown_ms", "adjustable"):
        assert monitor_key not in keys
