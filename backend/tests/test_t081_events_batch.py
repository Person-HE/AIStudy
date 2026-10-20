"""T-081 事件上报 API 单测（08-monitoring-domain.md；契约 §9、security §3.1/§3.2）。

映射表（规则→用例落点）：
- rule 2a：event_type 8 类白名单（focus/lesson_read 等旧类与大小写变体→400 #35，整批 0 行）。
- rule 2b：禁键（value/text/keystroke/clipboard/password/content/input 大小写不敏感）
  →整批 400 #34 且 DB 无行（不部分采纳；负向=服务端绕过前端预检直接注入同样拒）；
  白名单外未知键同拒；8 类各自分键白名单放行。
- rule 2c/2d：ts 超 now±1h → 202 逐条丢弃计 dropped（不落库）；meta 值 >500 同丢弃。
- rule 3：intervention 回执 meta.intervention_id → intervention_log.resolved=1；
  无效 id 仅日志忽略、同批其余事件照常落库。
- rule 4：batch_id 幂等（同 id 24h 内重复 → accepted=0 不重复落行；
  不同 id 同事件照收）；写失败重试 1 次（第二尝试成功即收）。
- 端点面：202 {accepted, dropped:[{index, reason}]}；空批 0 收；体非法 422 #1。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db
from tests.conftest import NOW

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _now(offset_s: float = 0.0) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=offset_s)).strftime(_ISO)


def _ev(etype: str, *, ts: str | None = None, meta: dict[str, Any] | None = None,
        page: str = "/plan") -> dict[str, Any]:
    return {"event_type": etype, "page_path": page, "ts": ts or _now(), "meta": meta}


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t081.db")
    with TestClient(main_mod.app) as c:
        yield c


def _ev_count_portal(client: TestClient, batch: str | None = None) -> int:
    async def count() -> int:
        sql = "SELECT COUNT(*) AS n FROM behavior_event WHERE user_id = :user_id"
        params: dict[str, Any] = {}
        if batch is not None:
            sql += " AND batch_id = :batch_id"
            params["batch_id"] = batch
        row = await db.q_one(sql, params)
        return int(row["n"])

    return client.portal.call(count)


def _log_via_portal(client: TestClient) -> list[dict[str, Any]]:
    async def rows() -> list[dict[str, Any]]:
        return await db.q(
            "SELECT id, resolved FROM intervention_log WHERE user_id = :user_id ORDER BY id", {}
        )

    return client.portal.call(rows)


def _mk_log(client: TestClient) -> int:
    async def build() -> int:
        row = await db.q_one(
            "INSERT INTO intervention_log (user_id, trigger, threshold_applied, action, "
            "resolved, created_at) VALUES (:user_id, 'switch_tab', 0, 'minigame', 0, :now) "
            "RETURNING id",
            {"now": NOW},
        )
        return int(row["id"])

    return client.portal.call(build)


# --------------------------------------------------------------------------- #
# 正常批：202 accepted + 8 类分键白名单放行
# --------------------------------------------------------------------------- #


def test_normal_batch_202_and_rows(client: TestClient):
    events = [
        _ev("click", meta={"x": 12, "y": 40, "target_tag": "button"}),
        _ev("dwell", meta={"duration_ms": 1500}),
        _ev("scroll", meta={"scroll_ratio": 0.3}),
        _ev("page_view", meta={"from": "/learn/1"}),
        _ev("focus_loss", meta={"duration_ms": 1000, "trigger": "switch_tab"}),
        _ev("focus_gain", meta={"duration_ms": 2000, "trigger": "focus"}),
        _ev("idle_tick", meta={"duration_ms": 30_000, "trigger": "idle"}),
    ]
    r = client.post("/api/v1/events/batch", json={"events": events, "batch_id": "b-ok-1"})
    assert r.status_code == 202
    body = r.json()
    assert set(body.keys()) == {"accepted", "dropped"}
    assert body["accepted"] == 7
    assert body["dropped"] == []
    assert _ev_count_portal(client) == 7


def test_meta_none_ok(client: TestClient):
    r = client.post(
        "/api/v1/events/batch", json={"events": [_ev("dwell")], "batch_id": "b-nometa"}
    )
    assert r.status_code == 202 and r.json()["accepted"] == 1


# --------------------------------------------------------------------------- #
# rule 2b：禁键整批 400 #34 且 DB 无行（server 侧注入负向=绕过前端预检）
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("key,value", [
    ("value", "偷藏的明文"),
    ("TEXT", "大小写不敏感"),
    ("keystroke", "a"),
    ("clipboard", "剪贴板"),
    ("password", "p@ss"),
    ("content", "正文"),
    ("input", "输入框"),
])
def test_forbidden_key_whole_batch_400_34_no_rows(client: TestClient, key: str, value: str):
    events = [
        _ev("click", meta={"x": 1, "y": 2, "target_tag": "div"}),
        _ev("dwell", meta={"duration_ms": 100, key: value}),  # 第二条藏禁键→整批拒
    ]
    r = client.post("/api/v1/events/batch", json={"events": events, "batch_id": "b-bad"})
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == "EVENT_META_FORBIDDEN"
    assert body["details"]["index"] == 1 and body["details"]["key"] == key
    assert _ev_count_portal(client) == 0  # 不部分采纳、不落任何行


def test_unknown_key_outside_whitelist_rejected(client: TestClient):
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("click", meta={"x": 1, "y": 2, "extra": "?"})], "batch_id": "b-x1"},
    )
    assert r.status_code == 400 and r.json()["code"] == "EVENT_META_FORBIDDEN"


def test_wrong_type_keymap_rejected(client: TestClient):
    """白名单分键：click 的 duration_ms 不在其脸 → 拒（security §3.1 分键权威）。"""
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("click", meta={"duration_ms": 5})], "batch_id": "b-xkey"},
    )
    assert r.status_code == 400 and r.json()["code"] == "EVENT_META_FORBIDDEN"


# --------------------------------------------------------------------------- #
# rule 2a：event_type 白名单（8 类外→400 #35 整批 0 行）
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("etype", ["focus", "lesson_read", "answer_response", "media_dislike", "CLICK"])
def test_bad_event_type_400_35(client: TestClient, etype: str):
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("click", meta={"x": 1, "y": 2}), _ev(etype)], "batch_id": "b-t"},
    )
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == "EVENT_TYPE_INVALID"
    assert body["details"]["index"] == 1
    assert _ev_count_portal(client) == 0


# --------------------------------------------------------------------------- #
# rule 1：单批 >200 → 413 #36；恰 200 → 收
# --------------------------------------------------------------------------- #


def test_batch_over_200_413_36(client: TestClient):
    events = [_ev("dwell", meta={"duration_ms": 1}) for _ in range(201)]
    r = client.post("/api/v1/events/batch", json={"events": events, "batch_id": "b-big"})
    assert r.status_code == 413
    body = r.json()
    assert body["code"] == "EVENT_BATCH_TOO_LARGE"
    assert body["details"]["count"] == 201 and body["details"]["max"] == 200
    assert _ev_count_portal(client) == 0


def test_batch_exactly_200_ok(client: TestClient):
    events = [_ev("dwell", meta={"duration_ms": 1}) for _ in range(200)]
    r = client.post("/api/v1/events/batch", json={"events": events, "batch_id": "b-200"})
    assert r.status_code == 202 and r.json()["accepted"] == 200


# --------------------------------------------------------------------------- #
# rule 2c/2d：软丢弃（202 内逐条 dropped 明细）
# --------------------------------------------------------------------------- #


def test_ts_out_of_window_dropped_not_stored(client: TestClient):
    events = [
        _ev("dwell", ts=_now(-7200.0), meta={"duration_ms": 1}),  # 超 1h 前
        _ev("dwell", ts=_now(7200.0), meta={"duration_ms": 2}),  # 超 1h 后
        _ev("dwell", ts=_now(-3500.0), meta={"duration_ms": 3}),  # 窗口内
    ]
    r = client.post("/api/v1/events/batch", json={"events": events, "batch_id": "b-ts"})
    assert r.status_code == 202
    body = r.json()
    assert body["accepted"] == 1
    assert body["dropped"] == [
        {"index": 0, "reason": "ts_out_of_window"},
        {"index": 1, "reason": "ts_out_of_window"},
    ]
    assert _ev_count_portal(client, "b-ts") == 1


def test_ts_invalid_dropped(client: TestClient):
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("dwell", ts="not-a-date", meta={"duration_ms": 1})],
              "batch_id": "b-tsx"},
    )
    assert r.status_code == 202
    body = r.json()
    assert body["accepted"] == 0
    assert body["dropped"] == [{"index": 0, "reason": "ts_invalid"}]


def test_meta_value_over_500_dropped(client: TestClient):
    events = [
        _ev("click", meta={"x": "x" * 501, "y": 2, "target_tag": "div"}),  # 超 500 → 丢弃
        _ev("click", meta={"x": 1, "y": 2, "target_tag": "button"}),  # 限内照收
    ]
    r = client.post("/api/v1/events/batch", json={"events": events, "batch_id": "b-len"})
    assert r.status_code == 202
    body = r.json()
    assert body["accepted"] == 1
    assert body["dropped"] == [{"index": 0, "reason": "meta_value_too_long"}]
    assert _ev_count_portal(client, "b-len") == 1


def test_ts_with_offset_normalized(client: TestClient):
    """带偏移 ts（+08:00 形态）同收；落库时间归一 UTC Z（幂等窗口字符串可比）。"""
    ts = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=8))).strftime(
        "%Y-%m-%dT%H:%M:%S+08:00"
    )
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("dwell", ts=ts, meta={"duration_ms": 5})], "batch_id": "b-off"},
    )
    assert r.status_code == 202 and r.json()["accepted"] == 1


# --------------------------------------------------------------------------- #
# rule 3：intervention 回执（resolved=1；无效 id 仅忽略）
# --------------------------------------------------------------------------- #


def test_intervention_receipt_resolves_log(client: TestClient):
    lid = _mk_log(client)
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("intervention", meta={"intervention_id": lid, "correct": True,
                                       "game_type": "quiz_fruit"}),
                         _ev("dwell", meta={"duration_ms": 5})],
              "batch_id": "b-iok"},
    )
    assert r.status_code == 202 and r.json()["accepted"] == 2
    logs = _log_via_portal(client)
    assert logs[0]["resolved"] == 1


def test_intervention_bad_id_ignored_batch_still_ok(client: TestClient):
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("intervention", meta={"intervention_id": 999999, "correct": False,
                                   "game_type": "match"}),
                         _ev("dwell", meta={"duration_ms": 9})],
              "batch_id": "b-ibad"},
    )
    assert r.status_code == 202
    body = r.json()
    assert body["accepted"] == 2  # 其余事件不受影响
    assert body["dropped"] == []
    assert _ev_count_portal(client, "b-ibad") == 2  # 非法回执只忽略回执本身，事件照落


def test_intervention_meta_missing_id_still_recorded(client: TestClient):
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("intervention", meta={"correct": True, "game_type": "match"})],
              "batch_id": "b-nil"},
    )
    assert r.status_code == 202 and r.json()["accepted"] == 1


# --------------------------------------------------------------------------- #
# rule 4：batch_id 幂等（24h 窗口）+ 写失败重试 1 次
# --------------------------------------------------------------------------- #


def test_same_batch_id_idempotent_zero_accepted(client: TestClient):
    events = [_ev("dwell", meta={"duration_ms": 7})]
    r1 = client.post("/api/v1/events/batch", json={"events": events, "batch_id": "b-dup"})
    assert r1.status_code == 202 and r1.json()["accepted"] == 1
    r2 = client.post("/api/v1/events/batch", json={"events": events, "batch_id": "b-dup"})
    assert r2.status_code == 202
    body = r2.json()
    assert body["accepted"] == 0 and body["dropped"] == []
    assert _ev_count_portal(client, "b-dup") == 1  # 不重复落行


def test_different_batch_id_same_events_ok(client: TestClient):
    events = [_ev("dwell", meta={"duration_ms": 7})]
    r1 = client.post("/api/v1/events/batch", json={"events": events, "batch_id": "b-a"})
    r2 = client.post("/api/v1/events/batch", json={"events": events, "batch_id": "b-b"})
    assert r1.json()["accepted"] == 1 and r2.json()["accepted"] == 1
    assert _ev_count_portal(client) == 2


def test_first_write_failure_retried_once_succeeds(client: TestClient, monkeypatch):
    """rule 4：写失败重试 1 次——首试 tx 抛错不落行，第二尝试成功即收。"""
    from app.modules.events import service as events_service

    real_tx = events_service.db.tx
    attempts = {"n": 0}

    def flaky():
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("boom first")
        return real_tx()

    monkeypatch.setattr(events_service.db, "tx", flaky)
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [_ev("dwell", meta={"duration_ms": 1})], "batch_id": "b-retry"},
    )
    assert r.status_code == 202 and r.json()["accepted"] == 1
    assert attempts["n"] == 2
    assert _ev_count_portal(client, "b-retry") == 1


# --------------------------------------------------------------------------- #
# 端点面：体非法 422 #1、空批 0 收
# --------------------------------------------------------------------------- #


def test_validation_body_422_1(client: TestClient):
    r = client.post(
        "/api/v1/events/batch",
        json={"events": [{"event_type": "click", "page_path": "", "ts": _now()}],
              "batch_id": "b-empty-page"},
    )
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


def test_empty_batch_zero_accepted(client: TestClient):
    r = client.post("/api/v1/events/batch", json={"events": [], "batch_id": "b-empty"})
    assert r.status_code == 202 and r.json()["accepted"] == 0
