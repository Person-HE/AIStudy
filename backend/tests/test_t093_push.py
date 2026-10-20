"""T-093 Web Push 全链路单测（09-notifications-domain.md T-093）。

映射表（任务→用例落点）：
- rule 1 POST /push/subscriptions：204 upsert by endpoint 幂等（同端点不加行、keys 更新）；
  缺 keys/缺 endpoint → 422 #1；重订复活 disabled_at；软删后再订=新行（不复活软删行）。
- rule 1 DELETE /push/subscriptions/{id}：204 软删；404 #2（重复退订亦 404）；
  退订后不再推送（push_send 无有效订阅 → 静默 0 发送、行保 unread，无码）。
- rule 2 POST /push/test：未订阅 → 409 #37（行不落）；有订阅 → 202 {notification_id}
  + mock transport 收到 endpoint/keys 与 {title,body,url}（无 biz_ref → url="/"）
  + 行 status='pushed'；
- rule 4 失败分级：410 → disabled_at 即置、不重试（calls==1）、后续发送跳过（再 test 409）；
  其他错误重试 1 次（calls==2）→ 终败 #38 + 站内降级行（inapp 孪生 unread）；
  第 2 次成功 → pushed，不抛码。
- rule 5 push_enabled 非 '1'（关断）→ 静默跳过（0 发送、行保 unread，无码——T-092 同口径）。
- rule 3 biz_ref_url 映射四型；push_send 幂等闸（终态行 0 发送）。
"""
from __future__ import annotations

import json
from typing import Any, Callable

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db
from app.core import notify as notify_mod
from app.core import webpush as W
from app.modules.push import service as push_service
from tests.conftest import NOW

_OK_SUB = {
    "endpoint": "https://push.example/endpoint-1",
    "keys": {"p256dh": "P256DH-KEY", "auth": "AUTH-SECRET"},
}


class FakeTransport:
    """可编排替身（验收"mock transport"）：plan[i]=异常则第 i 次调用抛出，None=成功。"""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.plan: list[Exception | None] = []

    def sender(self) -> Callable[[dict[str, Any], str], Any]:
        plan, calls = self.plan, self.calls

        async def _call(info: dict[str, Any], payload: str) -> None:
            calls.append({"info": dict(info), "payload": payload})
            idx = len(calls) - 1
            if idx < len(plan) and plan[idx] is not None:
                raise plan[idx]

        return _call


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t093.db")
    with TestClient(main_mod.app) as c:
        yield c


@pytest.fixture(autouse=True)
def _sender_seam():
    """每用例后必回真发送（防 seam 泄漏至其他测试文件）。"""
    yield
    W.set_push_sender(None)


# --------------------------------------------------------------------------- #
# rule 1：订阅 upsert / 复活 / 软删再订（服务面，db_conn 异步定式）
# --------------------------------------------------------------------------- #
async def test_subscribe_endpoint_upsert_idempotent(db_conn):  # noqa: ARG001
    await push_service.subscribe(_OK_SUB["endpoint"], dict(_OK_SUB["keys"]))
    await push_service.subscribe(_OK_SUB["endpoint"], {"p256dh": "P2", "auth": "A2"})
    rows = await db.admin_q(
        "SELECT endpoint, p256dh, auth, disabled_at, deleted_at FROM push_subscription"
    )
    assert len(rows) == 1  # 幂等：无新行
    assert rows[0]["p256dh"] == "P2" and rows[0]["auth"] == "A2"
    assert rows[0]["disabled_at"] is None and rows[0]["deleted_at"] is None


async def test_resubscribe_revives_disabled_and_softdelete_new_row(db_conn):  # noqa: ARG001
    # 预置已禁用端点 → 重订复活 disabled_at（端点重订代表客户端密钥重生成）
    await db.admin_execute(
        "INSERT INTO push_subscription (user_id, endpoint, p256dh, auth, created_at, disabled_at) "
        "VALUES (1, ?, 'P', 'A', ?, '2026-01-01T00:00:00Z')",
        (_OK_SUB["endpoint"], NOW),
    )
    await push_service.subscribe(_OK_SUB["endpoint"], dict(_OK_SUB["keys"]))
    rows = await db.admin_q("SELECT disabled_at FROM push_subscription WHERE deleted_at IS NULL")
    assert rows[0]["disabled_at"] is None
    # 退订（软删）→ 同 endpoint 再订 = 新行；软删行不复活（用户显式意图）
    sub_id = (await db.admin_q("SELECT id FROM push_subscription"))[0]["id"]
    await push_service.unsubscribe(sub_id)
    await push_service.subscribe(_OK_SUB["endpoint"], dict(_OK_SUB["keys"]))
    all_rows = await db.admin_q("SELECT deleted_at FROM push_subscription ORDER BY id")
    assert len(all_rows) == 2
    assert all_rows[0]["deleted_at"] is not None and all_rows[1]["deleted_at"] is None


async def test_unsubscribe_404_unknown_or_softdeleted(db_conn):  # noqa: ARG001
    await push_service.subscribe(_OK_SUB["endpoint"], dict(_OK_SUB["keys"]))
    from app.core.error_codes import ErrorCode
    from app.core.errors import AppError

    with pytest.raises(AppError):
        await push_service.unsubscribe(999)
    sub_id = (await db.admin_q("SELECT id FROM push_subscription"))[0]["id"]
    await push_service.unsubscribe(sub_id)
    with pytest.raises(AppError) as ei:  # 软删行不再可见
        await push_service.unsubscribe(sub_id)
    assert ei.value.code == ErrorCode.RESOURCE_NOT_FOUND


# --------------------------------------------------------------------------- #
# rule 1/4：路由面契约（client 同步定式，awaitables 走 client.portal）
# --------------------------------------------------------------------------- #
def test_push_keys_missing_422_validation_code(client: TestClient):  # noqa: ARG001
    res = client.post("/api/v1/push/subscriptions", json={"endpoint": _OK_SUB["endpoint"]})
    assert res.status_code == 422
    assert res.json()["code"] == "VALIDATION_ERROR"
    res = client.post("/api/v1/push/subscriptions", json={"keys": _OK_SUB["keys"]})
    assert res.status_code == 422
    assert res.json()["code"] == "VALIDATION_ERROR"
    rows = client.portal.call(db.admin_q, "SELECT id FROM push_subscription")
    assert len(rows) == 0


def test_unsubscribe_204_then_no_more_push(client: TestClient):  # noqa: ARG001
    res = client.post("/api/v1/push/subscriptions", json=_OK_SUB)
    assert res.status_code == 204
    sub_id = client.portal.call(
        db.scalar, "SELECT id FROM push_subscription WHERE user_id = :user_id"
    )
    res = client.delete(f"/api/v1/push/subscriptions/{sub_id}")
    assert res.status_code == 204
    deleted = client.portal.call(
        db.scalar,
        "SELECT deleted_at IS NOT NULL FROM push_subscription WHERE user_id = :user_id",
    )
    assert deleted
    # 重复 DELETE：软删行不再可见 → 404 #2
    res = client.delete(f"/api/v1/push/subscriptions/{sub_id}")
    assert res.status_code == 404
    assert res.json()["code"] == "RESOURCE_NOT_FOUND"
    # 退订后不再推送：无有效订阅 → push_send 静默（0 发送、行保 unread、无码）
    t = FakeTransport()
    W.set_push_sender(t.sender())
    nid = client.portal.call(
        notify_mod.notify, "inapp", "标题", "正文", {"type": "review", "id": 1}
    )
    client.portal.call(W.push_send, nid)
    assert len(t.calls) == 0
    rows = client.portal.call(db.admin_q, "SELECT status FROM notification")
    assert rows[0]["status"] == "unread"


# --------------------------------------------------------------------------- #
# rule 2/3/4：POST /push/test 端到端（mock transport）
# --------------------------------------------------------------------------- #
def test_push_test_409_when_not_subscribed(client: TestClient):  # noqa: ARG001
    res = client.post("/api/v1/push/test")
    assert res.status_code == 409
    assert res.json()["code"] == "PUSH_NOT_SUBSCRIBED"
    rows = client.portal.call(db.admin_q, "SELECT id FROM notification")
    assert len(rows) == 0  # 行不落


def _enable_push(client: TestClient) -> None:
    res = client.put("/api/v1/settings/push_enabled", json={"value": "1"})
    assert res.status_code == 200


def test_push_test_end_to_end_mock_transport(client: TestClient):  # noqa: ARG001
    client.post("/api/v1/push/subscriptions", json=_OK_SUB)
    _enable_push(client)
    t = FakeTransport()
    W.set_push_sender(t.sender())
    res = client.post("/api/v1/push/test")
    assert res.status_code == 202
    nid = res.json()["notification_id"]
    assert len(t.calls) == 1
    sent = t.calls[0]
    assert sent["info"]["endpoint"] == _OK_SUB["endpoint"]
    assert sent["info"]["keys"] == {"p256dh": "P256DH-KEY", "auth": "AUTH-SECRET"}
    # rule 3：payload {title, body, url}；测试行无 biz_ref → url="/"
    assert json.loads(sent["payload"]) == {
        "title": push_service.TEST_PUSH_TITLE,
        "body": push_service.TEST_PUSH_BODY,
        "url": "/",
    }
    rows = client.portal.call(
        db.admin_q, "SELECT status, channel FROM notification"
    )
    assert len(rows) == 1
    assert rows[0]["channel"] == "webpush" and rows[0]["status"] == "pushed"
    listed = client.get("/api/v1/notifications?status=all").json()
    assert listed["items"][0]["notification_id"] == nid


def test_push_test_gone_410_disables_no_retry_and_next_test_409(client: TestClient):  # noqa: ARG001
    client.post("/api/v1/push/subscriptions", json=_OK_SUB)
    _enable_push(client)
    t = FakeTransport()
    t.plan.append(W.PushSendError("endpoint gone 410", gone=True))
    W.set_push_sender(t.sender())
    res = client.post("/api/v1/push/test")
    assert res.status_code == 500
    assert res.json()["code"] == "PUSH_DELIVERY_FAILED"
    assert len(t.calls) == 1  # 410 → 即禁用、不重试（rule 4）
    rows = client.portal.call(
        db.admin_q,
        "SELECT disabled_at, deleted_at FROM push_subscription WHERE deleted_at IS NULL",
    )
    assert rows[0]["disabled_at"] is not None and rows[0]["deleted_at"] is None
    # 终败 → #38 + 降级站内：webpush 行 failed + inapp 孪生 unread 行
    notifs = client.portal.call(
        db.admin_q, "SELECT channel, status FROM notification ORDER BY id"
    )
    assert [(n["channel"], n["status"]) for n in notifs] == [
        ("webpush", "failed"),
        ("inapp", "unread"),
    ]
    # 后续发送跳过该订阅：active 过滤为空 → 再 test → 409 #37
    res = client.post("/api/v1/push/test")
    assert res.status_code == 409
    assert res.json()["code"] == "PUSH_NOT_SUBSCRIBED"


def test_push_test_generic_failure_retry_once_then_38_with_inapp_fallback(
    client: TestClient,
):  # noqa: ARG001
    client.post("/api/v1/push/subscriptions", json=_OK_SUB)
    _enable_push(client)
    t = FakeTransport()
    t.plan.extend([W.PushSendError("boom"), W.PushSendError("boom again")])
    W.set_push_sender(t.sender())
    res = client.post("/api/v1/push/test")
    assert res.status_code == 500
    assert res.json()["code"] == "PUSH_DELIVERY_FAILED"
    assert len(t.calls) == 2  # rule 4：其他错误重试 1 次
    notifs = client.portal.call(
        db.admin_q, "SELECT channel, status FROM notification ORDER BY id"
    )
    assert [(n["channel"], n["status"]) for n in notifs] == [
        ("webpush", "failed"),
        ("inapp", "unread"),
    ]


def test_push_test_retry_recovers_pushed(client: TestClient):  # noqa: ARG001
    client.post("/api/v1/push/subscriptions", json=_OK_SUB)
    _enable_push(client)
    t = FakeTransport()
    t.plan.extend([W.PushSendError("transient"), None])
    W.set_push_sender(t.sender())
    res = client.post("/api/v1/push/test")
    assert res.status_code == 202
    assert len(t.calls) == 2  # 第 1 次失败、第 2 次成功→pushed
    rows = client.portal.call(db.admin_q, "SELECT status FROM notification")
    assert len(rows) == 1 and rows[0]["status"] == "pushed"


def test_push_test_push_enabled_off_silent_skip(client: TestClient):  # noqa: ARG001
    client.post("/api/v1/push/subscriptions", json=_OK_SUB)
    res = client.put("/api/v1/settings/push_enabled", json={"value": "0"})
    assert res.status_code == 200
    t = FakeTransport()
    W.set_push_sender(t.sender())
    res = client.post("/api/v1/push/test")
    # rule 5/T-092 rule 3：开关关断静默跳过（无码）；自检行落库保持 unread
    assert res.status_code == 202
    assert len(t.calls) == 0
    rows = client.portal.call(db.admin_q, "SELECT status, channel FROM notification")
    assert rows[0]["channel"] == "webpush" and rows[0]["status"] == "unread"


# --------------------------------------------------------------------------- #
# rule 3/5：push_send 幂等闸 + AC-012-2 静默降级（服务面）
# --------------------------------------------------------------------------- #
async def test_push_send_no_subscription_silent_acs(db_conn):  # noqa: ARG001
    """AC-012-2：未订阅静默降级站内，不报错（dispatch 面）。"""
    t = FakeTransport()
    W.set_push_sender(t.sender())
    nid = await notify_mod.notify("inapp", "到期", "温一遍", {"type": "review", "id": 9})
    await W.push_send(nid)
    assert len(t.calls) == 0
    rows = await db.admin_q("SELECT status FROM notification")
    assert rows[0]["status"] == "unread"


async def test_push_send_idempotent_terminal_gate(db_conn):  # noqa: ARG001
    nid = await notify_mod.notify("inapp", "已读", "体", None)
    await db.admin_execute("UPDATE notification SET status='pushed' WHERE id=?", (nid,))
    t = FakeTransport()
    W.set_push_sender(t.sender())
    await W.push_send(nid)
    assert len(t.calls) == 0


# --------------------------------------------------------------------------- #
# rule 3：biz_ref → url 映射（T-095 前端同表）
# --------------------------------------------------------------------------- #
async def test_biz_ref_url_mapping_four_kinds(db_conn):  # noqa: ARG001
    assert W.biz_ref_url(json.dumps({"type": "review", "id": 7})) == "/review"
    assert W.biz_ref_url(json.dumps({"type": "media", "id": 33})) == "/learn/33"
    assert W.biz_ref_url(json.dumps({"type": "decompose", "id": 4})) == "/plan"
    assert W.biz_ref_url(None) == "/"
    assert W.biz_ref_url("not-json") == "/"
    assert W.biz_ref_url(json.dumps({"type": "media", "id": "x"})) == "/"
