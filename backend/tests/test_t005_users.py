"""T-005 本地身份（GET /me+cookie+设置白名单） —— 验收测试。

覆盖 01-scaffold.md T-005 验收：
- 首访拿到 Set-Cookie，后续请求解析成功
- PATCH nickname 30 字→422 VALIDATION_ERROR
- PUT /settings/{非白名单key} → 400 SETTING_KEY_LOCKED；push_enabled/nickname 正常读写（GET /settings 返回 items 数组）
"""
from __future__ import annotations

import re
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from app import main as main_mod
from app.core import db
from app.core.auth_middleware import (
    COOKIE_NAME,
    build_cookie_value,
    parse_cookie_value,
    sign,
)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """临时库全链路：lifespan（迁移+open_db+首访建号）+ 身份中间件。"""
    db_path = tmp_path / "t005.db"
    monkeypatch.setattr(main_mod, "DB_PATH", db_path)
    with TestClient(main_mod.app) as c:
        yield c
    db.set_local_user_id(None)  # 复位全局租户位，避免污染其他用例


# ---------- 规则 2：签名 cookie ----------

def test_cookie_sign_roundtrip_and_tamper() -> None:
    value = build_cookie_value(1)
    assert parse_cookie_value(value) == 1
    _, exp, sig = value.split(".")
    assert parse_cookie_value(f"1.{exp}.{'0' * 64}") is None  # 签名篡改
    assert parse_cookie_value(f"2.{exp}.{sign(2, int(exp))}") == 2  # 扩展位：他位用户可解析
    past_exp = int(time.time()) - 10
    assert parse_cookie_value(f"1.{past_exp}.{sign(1, past_exp)}") is None  # 过期
    assert parse_cookie_value("garbage") is None
    assert parse_cookie_value("x.1.2") is None


def test_first_visit_sets_httponly_lax_cookie(client: TestClient) -> None:
    resp = client.get("/api/v1/me")
    assert resp.status_code == 200
    raw = [v for k, v in resp.headers.items() if k.lower() == "set-cookie"]
    assert raw, "首访必须下发 Set-Cookie"
    cookie = raw[0]
    assert f"{COOKIE_NAME}=" in cookie
    assert "HttpOnly" in cookie and "samesite=lax" in cookie.lower()


def test_subsequent_request_reuses_valid_cookie(client: TestClient) -> None:
    r1 = client.get("/api/v1/me")
    assert r1.status_code == 200
    r2 = client.get("/api/v1/me")  # httpx 自动带 jar 中 cookie
    assert r2.status_code == 200
    assert "set-cookie" not in {k.lower() for k in r2.headers}  # 有效 cookie 不重复下发


def test_bad_cookie_rebuilt_not_rejected(client: TestClient) -> None:
    resp = client.get("/api/v1/me", headers={"Cookie": f"{COOKIE_NAME}=1.9999999999.{'d' * 64}"})
    assert resp.status_code == 200  # 签名错→重建（不报错、不换人）
    assert any("set-cookie" == k.lower() for k in resp.headers)


# ---------- 规则 1/3：GET /me、PATCH /me ----------

def test_me_shape_and_local_identity(client: TestClient) -> None:
    body = client.get("/api/v1/me").json()
    assert set(body) == {"user_id", "nickname", "level", "created_at"}
    assert body["user_id"] == 1
    assert body["nickname"] == "学习者"
    assert body["level"] == 1
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", body["created_at"])


def test_patch_nickname_ok(client: TestClient) -> None:
    resp = client.patch("/api/v1/me", json={"nickname": "阿加烈"})
    assert resp.status_code == 200
    assert resp.json()["nickname"] == "阿加烈"
    assert client.get("/api/v1/me").json()["nickname"] == "阿加烈"


def test_patch_nickname_30_chars_422(client: TestClient) -> None:
    resp = client.patch("/api/v1/me", json={"nickname": "字" * 30})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["details"]["field"], "422 必须给具体字段问题"


# ---------- 规则 4：设置白名单 ----------

def test_setting_locked_key_400(client: TestClient) -> None:
    resp = client.put("/api/v1/settings/forget_baseline", json={"value": "1"})
    assert resp.status_code == 400
    body = resp.json()
    assert body["code"] == "SETTING_KEY_LOCKED"
    assert body["message"] == "该参数不可修改"


def test_push_enabled_roundtrip_and_items_array(client: TestClient) -> None:
    got = client.put("/api/v1/settings/push_enabled", json={"value": "1"})
    assert got.status_code == 200
    assert got.json() == {"key": "push_enabled", "value": "1"}
    items = client.get("/api/v1/settings").json()
    assert isinstance(items["items"], list)
    assert {"key": "push_enabled", "value": "1"} in items["items"]
    assert client.put("/api/v1/settings/push_enabled", json={"value": "2"}).status_code == 422


def test_nickname_setting_syncs_user_table(client: TestClient) -> None:
    assert client.put("/api/v1/settings/nickname", json={"value": "小知"}).status_code == 200
    assert client.get("/api/v1/me").json()["nickname"] == "小知"  # 真源同步
    assert client.put("/api/v1/settings/nickname", json={"value": "超" * 21}).status_code == 422


# ---------- 规则 1：幂等建号（device_fp 不重生成，备份恢复依赖） ----------

def test_ensure_local_user_idempotent(client: TestClient, tmp_path) -> None:
    first = client.get("/api/v1/me").json()
    fp1 = sqlite3.connect(tmp_path / "t005.db").execute(
        "SELECT device_fp FROM user"
    ).fetchall()
    assert len(fp1) == 1 and len(fp1[0][0]) == 32
    with TestClient(main_mod.app) as c2:  # 模拟重启
        second = c2.get("/api/v1/me").json()
    assert second["created_at"] == first["created_at"]
    fp2 = sqlite3.connect(tmp_path / "t005.db").execute("SELECT device_fp FROM user").fetchall()
    assert fp2 == fp1  # 二次启动不新建、不换指纹
    rows = sqlite3.connect(tmp_path / "t005.db").execute("SELECT COUNT(*) FROM user").fetchone()
    assert rows == (1,)
