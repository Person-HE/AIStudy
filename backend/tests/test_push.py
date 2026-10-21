"""T-094 通知域 AC 面·push 与错误码（test_push.py，任务件命名）。

命名偏差登记（T-087 先例）：task 文件命名 test_notifications.py/test_push.py，
仓库既有口径 test_t09x_*——按任务件命名；本文件承接 AC-012-2 与错误码清单判分。

映射表（AC/规则 → 用例落点）：
- AC-012-2 未授权/未订阅=静默降级站内，不报错：无订阅时 push_send 静默 0 发送、
  站内行照落可见，全链无错误码；PUSH_NOT_SUBSCRIBED #37 仅在 /push/test 显式
  调用时 409（error-handling §2「可见/静默」列，运维面不炸 tick）。
- AC-012-2 关闭开关后不再推送：push_enabled='0' 时 /push/test 仅落行不发送（0 调）。
- 错误码清单逐条：#37 PUSH_NOT_SUBSCRIBED 409 / #38 PUSH_DELIVERY_FAILED 500+
  站内降级孪生行（ops §3，5xx 出可读 message）/ #2 RESOURCE_NOT_FOUND 404
  （read 未知 id）/ #1 VALIDATION_ERROR 422（订阅缺 keys 坏结构）。
- B20：PUSH_DISABLED 码已删——码表无此成员、1~50 连续不缺号（constitution）。
"""
from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import hooks
from app.core import webpush as W
from app.core.error_codes import ALL_CODES, ErrorCode, check_registry_continuous


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t094-push.db")
    with TestClient(main_mod.app) as c:
        yield c


class FakeTransport:
    """push 替身（与 T-093/T-092 同形）；plan[i]=异常则第 i 次抛出。"""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.plan: list[Exception | None] = []

    def sender(self):
        plan, calls = self.plan, self.calls

        async def _call(info: dict[str, Any], payload: str) -> None:
            calls.append({"info": dict(info), "payload": payload})
            idx = len(calls) - 1
            if idx < len(plan) and plan[idx] is not None:
                raise plan[idx]

        return _call


# --------------------------------------------------------------------------- #
# AC-012-2：未授权/未订阅 = 静默降级站内、不报错；#37 仅显式 /push/test 时出
# --------------------------------------------------------------------------- #
def test_ac012_2_unsubscribed_silent_no_error_and_37_only_for_explicit_test(
    client: TestClient,
):  # noqa: ARG001
    client.portal.call(
        hooks.emit_review_due, {"lp_id": 11, "title": "位运算", "review_task_id": 33}
    )
    out = client.get("/api/v1/notifications?status=unread").json()
    assert out["unread_count"] == 1  # 站内照落、可见（静默降级面）
    res = client.get("/api/v1/notifications")
    assert res.status_code == 200  # 全链不报错（无 500 / 无错误码响应）

    res = client.post("/api/v1/push/test")
    assert res.status_code == 409  # 仅显式 /push/test 时 409 #37（error-handling §2）
    body = res.json()
    assert body["code"] == "PUSH_NOT_SUBSCRIBED"
    assert body["message"] == "尚未授权浏览器通知"


def test_ac012_2_toggle_off_test_creates_row_but_silent(client: TestClient):  # noqa: ARG001
    res = client.put("/api/v1/settings/push_enabled", json={"value": "0"})
    assert res.status_code == 200
    res = client.post(
        "/api/v1/push/subscriptions",
        json={"endpoint": "https://push.example/ac", "keys": {"p256dh": "P", "auth": "A"}},
    )
    assert res.status_code == 204
    t = FakeTransport()
    W.set_push_sender(t.sender())
    res = client.post("/api/v1/push/test")
    assert res.status_code == 202
    nid = int(res.json()["notification_id"])
    assert len(t.calls) == 0  # 关断：不推送（AC-012-2）
    out = client.get("/api/v1/notifications?status=unread").json()
    assert {i["notification_id"] for i in out["items"]} == {nid}  # 站内照落仍可见


# --------------------------------------------------------------------------- #
# 错误码清单逐条
# --------------------------------------------------------------------------- #
def test_code_38_push_delivery_failed_with_inapp_fallback(client: TestClient):  # noqa: ARG001
    res = client.put("/api/v1/settings/push_enabled", json={"value": "1"})
    assert res.status_code == 200
    client.post(
        "/api/v1/push/subscriptions",
        json={"endpoint": "https://push.example/ac", "keys": {"p256dh": "P", "auth": "A"}},
    )
    t = FakeTransport()
    err = W.PushSendError("boom", gone=False)
    t.plan = [err, err]  # 首发+重试均败 → 终败 #38
    W.set_push_sender(t.sender())
    res = client.post("/api/v1/push/test")
    assert res.status_code == 500
    body = res.json()
    assert body["code"] == "PUSH_DELIVERY_FAILED"
    assert body["message"] == "推送失败，已降级站内通知"
    assert len(t.calls) == 2  # 重试 1 次（ops §3）
    out = client.get("/api/v1/notifications?status=unread").json()
    channels = {i["channel"] for i in out["items"]}
    assert channels == {"webpush", "inapp"}  # inapp 降级孪生行存在且可见


def test_code_2_read_unknown_id_404(client: TestClient):  # noqa: ARG001
    res = client.post("/api/v1/notifications/99999/read")
    assert res.status_code == 404
    body = res.json()
    assert body["code"] == "RESOURCE_NOT_FOUND"


def test_code_1_subscribe_missing_keys_422(client: TestClient):  # noqa: ARG001
    res = client.post("/api/v1/push/subscriptions", json={"endpoint": "https://push.example/x"})
    assert res.status_code == 422
    body = res.json()
    assert body["code"] == "VALIDATION_ERROR"


# --------------------------------------------------------------------------- #
# B20：PUSH_DISABLED 已删；码表 1~50 连续不缺号
# --------------------------------------------------------------------------- #
def test_b20_push_disabled_code_removed_and_registry_continuous():  # noqa: ARG001
    assert "PUSH_DISABLED" not in ErrorCode.__members__
    names = {code.name for code in ALL_CODES}
    assert {"PUSH_NOT_SUBSCRIBED", "PUSH_DELIVERY_FAILED"} <= names
    check_registry_continuous()  # 1~50 无缺号无重号（不抛即过）
