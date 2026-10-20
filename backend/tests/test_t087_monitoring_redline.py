"""T-087 监测域异常分支与红线单测（AC-013；08-monitoring-domain.md T-087）。

映射表（规则→用例落点；T-081/T-082 已覆盖的历史用例不重复，只补缺口）：
- rule 1 AC-013-1：正常采集落库 → 202 accepted>0 且行数落位（与 T-081 正常批同路径再验）。
- rule 1 AC-013-2：阈值触发介入 → 分级数值走 T-082（L1/L2 边界 179/180/300s 等用例）；
  前端可见性（hint toast/popup→overlay 分派/离线降级）由 T-085/T-086 前端套
  （src/services/watchdog.focus.test.ts + components/monitoring/monitoring-components.test.ts
  ——任务书 `__tests__/watchdog.spec.ts` 按本仓 vitest 就地同址约定落位）断言；
  后端红线补 /monitoring/status 对常量逐值透传一致性。
- rule 2 敏感不落库（负向=服务端注入）：正常写入后 behavior_event 全表扫描——
  每行 meta 的键（大小写不敏感）不得触及禁键、值长度 ≤500；
  混合批藏禁键→整批 400 #34 且行数不增（不部分采纳）。
- rule 3 错误码列全：#34(EVENT_META_FORBIDDEN)/#35(EVENT_TYPE_INVALID)/#36
  (EVENT_BATCH_TOO_LARGE)/#1(VALIDATION_ERROR：focus trigger 枚举外/字段缺)；
  B13 红线：EVENT_STORE_FAILED 不是表内码，写失败重试仍败→通用 INTERNAL_ERROR #3 500 路径。
- rule 4 常量一致性：ops §2 D1 阈值 IDLE_MS/STRONG_MS/SWITCH_TAB_IMMEDIATE/HINT_COOLDOWN_MS/
  STRONG_COOLDOWN_MS/STRONG_MAX_PER_DAY 与常量表逐值比对。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.config import constants as C
from app.core import db
from app.core.error_codes import ALL_CODES

_ISO = "%Y-%m-%dT%H:%M:%SZ"

FORBIDDEN_LOW = {"value", "text", "input", "keystroke", "clipboard", "password", "content"}


def _now(offset_s: float = 0.0) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=offset_s)).strftime(_ISO)


def _ev(etype: str, *, ts: str | None = None, meta: dict[str, Any] | None = None,
        page: str = "/plan") -> dict[str, Any]:
    return {"event_type": etype, "page_path": page, "ts": ts or _now(), "meta": meta}


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t087.db")
    with TestClient(main_mod.app) as c:
        yield c


@pytest.fixture()
def client_quiet(tmp_path, monkeypatch: pytest.MonkeyPatch):
    """写失败通用 500 路径用：不向测试进程重抛服务端异常。"""
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t087q.db")
    with TestClient(main_mod.app, raise_server_exceptions=False) as c:
        yield c


def _ev_count_portal(client: TestClient) -> int:
    async def count() -> int:
        row = await db.q_one(
            "SELECT COUNT(*) AS n FROM behavior_event WHERE user_id = :user_id", {}
        )
        return int(row["n"])

    return client.portal.call(count)


# --------------------------------------------------------------------------- #
# rule 4：常量一致性（ops §2 D1 阈值逐值比对）+ /monitoring/status 透传一致
# --------------------------------------------------------------------------- #


def test_threshold_constants_match_ops_d1():
    assert C.IDLE_MS == 180_000  # 弱失焦 3 分钟 → L1
    assert C.STRONG_MS == 300_000  # 强失焦 5 分钟 → L2
    assert C.IDLE_MS < C.STRONG_MS
    assert C.SWITCH_TAB_IMMEDIATE is True  # switch_tab 不设门槛即时强介入
    assert C.HINT_COOLDOWN_MS == 600_000  # L1 冷却 10 分钟
    assert C.STRONG_COOLDOWN_MS == 1_800_000  # L2 冷却 30 分钟
    assert C.STRONG_MAX_PER_DAY == 4  # 强介入日上限 ≤4
    assert len(C.HINT_TEXTS) >= 3  # 常量组 ≥3 条轮换文案


def test_status_endpoint_passthrough_matches_constants(client: TestClient):
    r = client.get("/api/v1/monitoring/status")
    assert r.status_code == 200
    body = r.json()
    assert body["thresholds"]["idle_ms"] == C.IDLE_MS
    assert body["thresholds"]["strong_ms"] == C.STRONG_MS
    assert body["hint_cooldown_ms"] == C.HINT_COOLDOWN_MS
    assert body["adjustable"] is False


# --------------------------------------------------------------------------- #
# rule 1 AC-013-1：正常采集落库
# --------------------------------------------------------------------------- #


def test_ac013_1_normal_collection_persisted(client: TestClient):
    events = [
        _ev("click", meta={"x": 3, "y": 4, "target_tag": "nav"}),
        _ev("dwell", meta={"duration_ms": 2200}),
        _ev("idle_tick", meta={"duration_ms": 30_000, "trigger": "idle"}),
    ]
    r = client.post("/api/v1/events/batch", json={"events": events, "batch_id": "b013-1"})
    assert r.status_code == 202
    assert r.json()["accepted"] == 3  # accepted>0
    assert _ev_count_portal(client) == 3


# --------------------------------------------------------------------------- #
# rule 2：敏感不落库——全表扫描 + 混合批禁键负向
# --------------------------------------------------------------------------- #


def test_ac013_no_forbidden_value_in_db_after_writes(client: TestClient):
    """正向写入（含 intervention 回执的 correct/game_type 白名单键）后全表扫描红线。"""
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [
            _ev("click", meta={"x": 8, "y": 9, "target_tag": "button"}),
            _ev("scroll", meta={"scroll_ratio": 0.42}),
            _ev("page_view", meta={"from": "/learn/12"}),
            _ev("focus_loss", meta={"duration_ms": 4000, "trigger": "switch_tab"}),
            _ev("intervention", meta={"intervention_id": 555, "correct": True,
                                      "game_type": "quiz_fruit"}),  # 无效 id 仅忽略事件照落
                ], "batch_id": "b013-2"},
    )
    assert r.status_code == 202 and r.json()["accepted"] == 5

    async def rows() -> list[dict[str, Any]]:
        return await db.q(
            "SELECT event_type, meta FROM behavior_event WHERE user_id = :user_id", {}
        )

    all_rows = client.portal.call(rows)
    assert len(all_rows) == 5
    for row in all_rows:
        meta = json.loads(row["meta"]) if row["meta"] else {}
        lower = {k.lower() for k in meta}
        assert not (FORBIDDEN_LOW & lower), (row["event_type"], meta)
        for v in meta.values():
            assert len(str(v)) <= 500


def test_mixed_batch_with_forbidden_key_rejected_rows_not_grow(client: TestClient):
    pre = [
        _ev("click", meta={"x": 1, "y": 2, "target_tag": "div"}),
        _ev("dwell", meta={"duration_ms": 5}),
    ]
    ok = client.post("/api/v1/events/batch", json={"events": pre, "batch_id": "b013-3a"})
    assert ok.status_code == 202 and ok.json()["accepted"] == 2
    bad = [
        _ev("click", meta={"x": 1, "y": 2, "target_tag": "div"}),
        _ev("dwell", meta={"duration_ms": 5, "Text": "明文"}),
    ]
    r = client.post("/api/v1/events/batch", json={"events": bad, "batch_id": "b013-3b"})
    assert r.status_code == 400 and r.json()["code"] == "EVENT_META_FORBIDDEN"
    assert r.json()["details"]["key"] == "Text"
    assert _ev_count_portal(client) == 2  # 行数不增（禁批零采纳）


# --------------------------------------------------------------------------- #
# rule 3：错误码列全（#34/#35/#36/#1）+ B13（写失败→通用 500，非表内码）
# --------------------------------------------------------------------------- #


def test_error_codes_column_reachable(client: TestClient):
    body34 = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("click", meta={"x": 1, "password": "leak"})],
              "batch_id": "b013-34"},
    )
    assert body34.status_code == 400 and body34.json()["code"] == "EVENT_META_FORBIDDEN"

    body35 = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("CLICK")], "batch_id": "b013-35"},
    )
    assert body35.status_code == 400 and body35.json()["code"] == "EVENT_TYPE_INVALID"

    body36 = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("dwell", meta={"duration_ms": 1})] * 201, "batch_id": "b013-36"},
    )
    assert body36.status_code == 413 and body36.json()["code"] == "EVENT_BATCH_TOO_LARGE"

    focus422 = client.post(
        "/api/v1/monitoring/focus",
        json={"trigger": "multitask", "duration_ms": 0, "page_path": "/plan"},  # 枚举外
    )
    assert focus422.status_code == 422 and focus422.json()["code"] == "VALIDATION_ERROR"

    focus422b = client.post(
        "/api/v1/monitoring/focus",
        json={"trigger": "idle", "page_path": "/plan"},  # 字段缺 duration_ms
    )
    assert focus422b.status_code == 422 and focus422b.json()["code"] == "VALIDATION_ERROR"


def test_event_store_failed_is_not_a_registry_code():
    """B13 红线：EVENT_STORE_FAILED 非表内码（写失败→通用 INTERNAL_ERROR #3 500 路径）。"""
    assert "EVENT_STORE_FAILED" not in {code.name for code in ALL_CODES}
    assert {c.name for c in ALL_CODES} >= {"EVENT_META_FORBIDDEN", "EVENT_TYPE_INVALID",
                                           "EVENT_BATCH_TOO_LARGE", "VALIDATION_ERROR",
                                           "INTERNAL_ERROR"}


def test_write_failure_double_returns_generic_500(client_quiet: TestClient, monkeypatch):
    from app.modules.events import service as events_service

    def always_boom():
        raise RuntimeError("store down")  # 重试 1 次仍败→raise→通用 INTERNAL_ERROR 500

    monkeypatch.setattr(events_service.db, "tx", always_boom)
    r = client_quiet.post(
        "/api/v1/events/batch",
        json={"events": [_ev("dwell", meta={"duration_ms": 1})], "batch_id": "b013-fail"},
    )
    assert r.status_code == 500
    body = r.json()
    assert body["code"] == "INTERNAL_ERROR"  # 通用路径（B13：无 EVENT_STORE_FAILED 码）

    async def count() -> int:
        row = await db.q_one(
            "SELECT COUNT(*) AS n FROM behavior_event WHERE user_id = :user_id", {}
        )
        return int(row["n"])

    assert client_quiet.portal.call(count) == 0
