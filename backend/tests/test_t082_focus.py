"""T-082 失焦分级决策（决策点⑧）单测（08-monitoring-domain.md；ops §2 冻结值）。

映射表（任务→用例落点）：
- 分级边界（L0/L1/L2 阈值，IDLE_MS=180000 / STRONG_MS=300000）：
  179000→none（未触发）、180000/181000/299000→hint（本地分级，**0 次 AI 调用**、0 log 行）、
  300000/301000→强介入（AI 二选一，建 intervention_log 带 id）。
- switch_tab 立即强介入分支（不设 duration 门槛）。
- 冷却：hint 600s 内二次→none+remaining>0（不调 AI）；strong 30min 内二次→log 仍 1 行、
  AI 仅初次调用。
- 日上限：当日至 5 次→action=none 且 cooldown_remaining_ms>0、log 不再增长（不调 AI）。
- popup/minigame 落差：minigame 响应含 game 三键；popup 无 game 键——两形都建 log 带 id；
  hint 响应无 intervention_id 键且无 log 行（rule 4）。
- AI 降级（R1-B8）:AI_UNAVAILABLE/AI_TIMEOUT/AI_OUTPUT_INVALID→本地 popup（reason=降级
  文案、log 行 degraded=true、仍带 intervention_id）。
- 422 #1：trigger 枚举外 / duration_ms 缺失（管网）。
- 状态隔离：autouse 复位 hint 状态/熔断/transport（同 T-073 口径）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import LLMTimeout, LLMUnavailable, TransportResult
from app.config import constants as C
from app.core import db
from tests.conftest import NOW, UNREACHABLE

_ISO = "%Y-%m-%dT%H:%M:%SZ"


class MonitorTransport:
    """非流式替身：按序列回返 payloadJSON；raise_exc 优先（AI 失败降级路径）。"""

    def __init__(self, payloads: list[dict[str, Any]], *, exc: Exception | None = None) -> None:
        self._payloads = payloads
        self._exc = exc
        self.calls = 0
        self.messages_seen: list[list[dict[str, str]]] = []

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> Any:
        self.calls += 1
        self.messages_seen.append(messages)
        if self._exc is not None:
            raise self._exc
        idx = min(self.calls - 1, len(self._payloads) - 1)
        return TransportResult(
            text=json.dumps(self._payloads[idx], ensure_ascii=False), tokens_in=1, tokens_out=1
        )

    async def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):
        raise AssertionError("focus 不应用流式通道")


def _stub(payloads: list[dict[str, Any]], *, exc: Exception | None = None) -> MonitorTransport:
    t = MonitorTransport(payloads, exc=exc)
    set_transport(t)
    return t


_MINI_GAME = {
    "game_type": "quiz_fruit",
    "payload": {"question": "二叉树先序遍历顺序是？", "options": ["根左右", "左根右", "左右根"],
                "answer_index": 0},
}


def _focus(trigger: str = "idle", *, duration: int = 181_000, page: str = "/learn/1") -> dict[str, Any]:
    return {"trigger": trigger, "duration_ms": duration, "page_path": page}


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t082.db")
    with TestClient(main_mod.app) as c:
        yield c


@pytest.fixture(autouse=True)
def _monitor_guard():
    from app.modules.monitoring import service as monitoring_service

    monitoring_service.reset_focus_state()
    set_transport(UNREACHABLE)
    reset_circuit()
    yield
    monitoring_service.reset_focus_state()
    set_transport(UNREACHABLE)
    reset_circuit()


def _log_rows(client: TestClient) -> list[dict[str, Any]]:
    async def rows() -> list[dict[str, Any]]:
        return await db.q(
            "SELECT id, trigger, threshold_applied, action, ai_decision, resolved, created_at "
            "FROM intervention_log WHERE user_id = :user_id ORDER BY id",
            {},
        )

    return client.portal.call(rows)


def _seed_strong(client: TestClient, n: int, *, minutes_ago: float) -> None:
    """直插 n 条强介入行（created_at=minutes_ago 前；跨日钳制≈day_start，防 UTC 跨日漂移）。"""
    day_start = datetime.now(timezone.utc).strftime("%Y-%m-%d") + "T00:00:00Z"
    created = max(
        day_start,
        (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).strftime(_ISO),
    )

    async def build() -> None:
        await db.execute(
            "INSERT INTO intervention_log (user_id, trigger, threshold_applied, action, "
            "ai_decision, resolved, created_at) "
            "VALUES (:user_id, 'switch_tab', 1, 'popup', NULL, 0, :created)",
            {"created": created},
        )

    for _ in range(n):
        client.portal.call(build)


# --------------------------------------------------------------------------- #
# 分级边界（验收：边界 4 断言全对 + 两个精确边界）
# --------------------------------------------------------------------------- #


def test_idle_179s_none(client: TestClient):
    stub = _stub([])
    r = client.post("/api/v1/monitoring/focus", json=_focus(duration=179_000))
    assert r.status_code == 200
    assert r.json() == {"action": "none", "reason": "below_threshold", "cooldown_remaining_ms": 0}
    assert stub.calls == 0  # L0 不调 AI
    assert _log_rows(client) == []  # 不建 log


def test_idle_180s_hint(client: TestClient):
    stub = _stub([])
    r = client.post("/api/v1/monitoring/focus", json=_focus(duration=180_000))  # 精确 3min
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"action", "reason", "cooldown_remaining_ms"}
    assert body["action"] == "hint"
    assert body["reason"] in C.HINT_TEXTS  # 文案组轮换下发（常量表）
    assert body["cooldown_remaining_ms"] == C.HINT_COOLDOWN_MS
    assert stub.calls == 0  # L1 本地分级，不调 AI
    assert _log_rows(client) == []  # none/hint 不建 log


def test_idle_181s_hint(client: TestClient):
    r = client.post("/api/v1/monitoring/focus", json=_focus(duration=181_000))
    assert r.status_code == 200
    assert r.json()["action"] == "hint"


def test_idle_299s_hint(client: TestClient):
    r = client.post("/api/v1/monitoring/focus", json=_focus(duration=299_000))
    assert r.status_code == 200
    assert r.json()["action"] == "hint"


def test_idle_300s_strong_builds_log(client: TestClient):
    stub = _stub([{"action": "popup", "reason": "闲太久了，回来吧"}])
    r = client.post("/api/v1/monitoring/focus", json=_focus(duration=300_000))  # 精确 5min
    body = r.json()
    assert body["action"] == "popup"
    assert "intervention_id" in body
    rows = _log_rows(client)
    assert len(rows) == 1 and rows[0]["id"] == body["intervention_id"]
    assert rows[0]["action"] == "popup" and rows[0]["resolved"] == 0
    assert rows[0]["trigger"] == "idle" and rows[0]["threshold_applied"] == 300000.0
    decision = json.loads(rows[0]["ai_decision"])
    assert decision["action"] == "popup" and decision["degraded"] is False
    assert body["cooldown_remaining_ms"] == C.STRONG_COOLDOWN_MS
    assert stub.calls == 1


def test_idle_301s_strong(client: TestClient):
    _stub([{"action": "popup", "reason": "r"}])
    r = client.post("/api/v1/monitoring/focus", json=_focus(duration=301_000))
    assert r.json()["action"] in {"popup", "minigame"}


# --------------------------------------------------------------------------- #
# switch_tab：立即强介入（duration 0 也走 L2）
# --------------------------------------------------------------------------- #


def test_switch_tab_immediate_strong(client: TestClient):
    stub = _stub([{"action": "popup", "reason": "切走了"}])
    r = client.post("/api/v1/monitoring/focus", json=_focus("switch_tab", duration=0))
    body = r.json()
    assert body["action"] == "popup" and "intervention_id" in body
    rows = _log_rows(client)
    assert rows[0]["trigger"] == "switch_tab"
    assert stub.calls == 1


# --------------------------------------------------------------------------- #
# minigame（AI 出题入 game 字段——B8 决策点⑧）
# --------------------------------------------------------------------------- #


def test_minigame_response_game_payload_three_keys(client: TestClient):
    _stub([{"action": "minigame", "reason": "玩个小游戏回神", "game": _MINI_GAME}])
    r = client.post("/api/v1/monitoring/focus", json=_focus(duration=301_000))
    body = r.json()
    assert body["action"] == "minigame"
    game = body["game"]
    assert game["game_type"] == "quiz_fruit"
    assert set(game["payload"].keys()) == {"question", "options", "answer_index"}
    assert isinstance(body["intervention_id"], int)
    rows = _log_rows(client)
    assert rows[0]["action"] == "minigame"


def test_ai_says_minigame_without_game_degrades_popup(client: TestClient):
    """AI 选 minigame 漏发 game → 输出不完整即失败 → 本地降级 popup。"""
    _stub([{"action": "minigame", "reason": ""}])
    r = client.post("/api/v1/monitoring/focus", json=_focus(duration=301_000))
    body = r.json()
    assert body["action"] == "popup" and "game" not in body
    assert "intervention_id" in body
    rows = _log_rows(client)
    assert json.loads(rows[0]["ai_decision"])["degraded"] is True


def test_ai_says_hint_rejected_by_schema_degrades(client: TestClient):
    """强介入二选一硬边界：AI 输出 hint → schema 拒（重试仍坏→#23）→ 本地降级 popup。"""
    _stub([{"action": "hint", "reason": "x"}])
    r = client.post("/api/v1/monitoring/focus", json=_focus(duration=301_000))
    assert r.json()["action"] == "popup"


# --------------------------------------------------------------------------- #
# 冷却（hint 10min / strong 30min）
# --------------------------------------------------------------------------- #


def test_hint_cooldown_second_is_none(client: TestClient):
    stub = _stub([])
    first = client.post("/api/v1/monitoring/focus", json=_focus(duration=181_000))
    assert first.json()["action"] == "hint"
    second = client.post("/api/v1/monitoring/focus", json=_focus(duration=299_000))
    body = second.json()
    assert body["action"] == "none"
    assert body["reason"] == "hint_cooldown"
    assert 0 < body["cooldown_remaining_ms"] <= C.HINT_COOLDOWN_MS
    assert stub.calls == 0  # 冷却内不调 AI，两次 hint 共 0 次
    assert _log_rows(client) == []


def test_strong_cooldown_client_second_none(client: TestClient):
    stub = _stub([{"action": "popup", "reason": "r"}])
    first = client.post("/api/v1/monitoring/focus", json=_focus("switch_tab", duration=0))
    assert first.json()["action"] == "popup"
    second = client.post("/api/v1/monitoring/focus", json=_focus("switch_tab", duration=0))
    body = second.json()
    assert body["action"] == "none"
    assert body["reason"] == "strong_cooldown"
    assert 0 < body["cooldown_remaining_ms"] <= C.STRONG_COOLDOWN_MS
    assert stub.calls == 1  # 冷却内不调 AI
    rows = _log_rows(client)
    assert len(rows) == 1  # 不重复落痕


# --------------------------------------------------------------------------- #
# 日上限（当日 ≤4 次）——验收：第 5 次→none 且 cooldown_remaining_ms>0
# --------------------------------------------------------------------------- #


def test_day_limit_fifth_none_remaining_gt0(client: TestClient):
    stub = _stub([])
    _seed_strong(client, 4, minutes_ago=0.1)  # 4 条今日强制介入（回执未落，护栏按行数断）
    r = client.post("/api/v1/monitoring/focus", json=_focus("switch_tab", duration=0))
    body = r.json()
    assert body["action"] == "none"
    assert body["cooldown_remaining_ms"] > 0
    assert stub.calls == 0  # 日上限外不调 AI
    rows = _log_rows(client)
    assert len(rows) == 4  # 不再增长


def test_day_limit_pure_branch_still_none(client: TestClient):
    """4 条今日介入但均已出 strong 冷却窗（>30min，跨日钳制）→ 日上限分支独立拦截。"""
    stub = _stub([])
    _seed_strong(client, 4, minutes_ago=40)
    r = client.post("/api/v1/monitoring/focus", json=_focus("switch_tab", duration=0))
    body = r.json()
    assert body["action"] == "none"
    assert stub.calls == 0
    rows = _log_rows(client)
    assert len(rows) == 4


# --------------------------------------------------------------------------- #
# AI 降级（R1-B8 本地阈值执行 popup）
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("exc", [LLMUnavailable("down"), LLMTimeout("slow")])
def test_ai_down_degrades_popup_local(client: TestClient, exc: Exception):
    _stub([], exc=exc)
    r = client.post("/api/v1/monitoring/focus", json=_focus("switch_tab", duration=0))
    assert r.status_code == 200
    body = r.json()
    assert body["action"] == "popup"
    assert body["reason"] == C.STRONG_DEGRADE_REASON  # 降级文案（常量表）
    assert isinstance(body["intervention_id"], int)
    rows = _log_rows(client)
    assert len(rows) == 1  # 降级 popup 照常落痕
    assert json.loads(rows[0]["ai_decision"])["degraded"] is True


def test_ai_garbage_output_degrades_popup(client: TestClient):
    """结构化校验失败（#23 路径）→ 同走本地降级 popup（输出不完整即失败）。"""

    class GarbageTransport:
        calls = 0

        async def complete(self, messages, *, timeout, json_mode=False, max_tokens: int | None = None):  # type: ignore[override]
            self.calls += 1
            return TransportResult(text="不是 JSON", tokens_in=1, tokens_out=1)

        async def stream(self, messages, *, first_byte_timeout):  # pragma: no cover
            raise AssertionError("focus 不应用流式通道")

    set_transport(GarbageTransport())
    r = client.post("/api/v1/monitoring/focus", json=_focus("switch_tab", duration=0))
    assert r.status_code == 200
    body = r.json()
    assert body["action"] == "popup" and body["reason"] == C.STRONG_DEGRADE_REASON


# --------------------------------------------------------------------------- #
# 端点面 422（pydantic 管网）
# --------------------------------------------------------------------------- #


def test_trigger_out_of_enum_422_1(client: TestClient):
    r = client.post("/api/v1/monitoring/focus", json=_focus("focus"))
    assert r.status_code == 422
    assert r.json()["code"] == "VALIDATION_ERROR"


def test_missing_duration_422_1(client: TestClient):
    r = client.post(
        "/api/v1/monitoring/focus",
        json={"trigger": "idle", "page_path": "/learn/1"},
    )
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"


# --------------------------------------------------------------------------- #
# 响应契约键面（§9）
# --------------------------------------------------------------------------- #


def test_response_keys_exactness(client: TestClient):
    stub = _stub([{"action": "minigame", "reason": "拉回", "game": _MINI_GAME}])
    r = client.post("/api/v1/monitoring/focus", json=_focus(duration=301_000))
    keys = set(r.json().keys())
    assert keys <= {"action", "reason", "cooldown_remaining_ms", "intervention_id", "game"}
    assert {"action", "reason", "cooldown_remaining_ms", "intervention_id"} <= keys
    hint = client.post("/api/v1/monitoring/focus", json=_focus(duration=180_000))
    assert set(hint.json().keys()) == {"action", "reason", "cooldown_remaining_ms"}  # hint 无 id 键
    assert stub.calls == 1 and stub.messages_seen, "强介入初次调用了 AI"
