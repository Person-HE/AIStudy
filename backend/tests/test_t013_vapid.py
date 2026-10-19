"""T-013 VAPID 密钥生命周期 + 公钥下发端点单测（ops §7、constitution 一.7、验收 1）。"""
from __future__ import annotations

import base64
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core import vapid


def _env_dict(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            out[k.strip()] = v
    return out


@pytest.fixture()
def blank_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    env = tmp_path / ".env"
    env.write_text(
        "AI_BACKEND=CLOUD\nVAPID_PUBLIC_KEY=\nVAPID_PRIVATE_KEY=\nCOOKIE_SECRET=keep-me\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "vapid_public_key", "")
    monkeypatch.setattr(settings, "vapid_private_key", "")
    return env


def _b64url_len(value: str) -> int:
    return len(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))


def test_first_run_generates_p256_pair(blank_env: Path) -> None:
    assert vapid.ensure_vapid_keys(blank_env) is True
    env = _env_dict(blank_env)
    public = vapid.decode_public_key(env["VAPID_PUBLIC_KEY"])
    assert len(public) == 65 and public[0] == 0x04  # 未压缩点 0x04||X||Y
    assert _b64url_len(env["VAPID_PRIVATE_KEY"]) == 32  # d 定长 32B
    assert env["COOKIE_SECRET"] == "keep-me"  # 其余行不动（含 COOKIE_SECRET）
    assert env["AI_BACKEND"] == "CLOUD"
    # 内存态同步：本轮运行立即可用，无需重启
    assert settings.vapid_public_key == env["VAPID_PUBLIC_KEY"]
    assert settings.vapid_private_key == env["VAPID_PRIVATE_KEY"]


def test_restart_does_not_regenerate(blank_env: Path) -> None:
    vapid.ensure_vapid_keys(blank_env)
    first = blank_env.read_text(encoding="utf-8")
    # 模拟重启：settings 已带值 → 原样保留（ops §7 重启不变；换 key 会使订阅全失效）
    assert vapid.ensure_vapid_keys(blank_env) is False
    assert blank_env.read_text(encoding="utf-8") == first


def test_missing_lines_are_appended(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = tmp_path / ".env"
    env.write_text("PORT=8787\n", encoding="utf-8")
    monkeypatch.setattr(settings, "vapid_public_key", "")
    monkeypatch.setattr(settings, "vapid_private_key", "")
    vapid.ensure_vapid_keys(env)
    kv = _env_dict(env)
    assert kv["PORT"] == "8787"
    assert len(vapid.decode_public_key(kv["VAPID_PUBLIC_KEY"])) == 65


def test_vapid_public_key_endpoint() -> None:
    from app.main import app

    with TestClient(app) as client:
        resp = client.get("/api/v1/push/vapid-public-key")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {"public_key"}
    assert len(vapid.decode_public_key(body["public_key"])) == 65


def test_repo_env_has_two_vapid_after_lifespan() -> None:
    """验收 1：真实 .env 经首运行出现两项 VAPID 且重启不重新生成（lifespan 已跑过）。"""
    from app.config import ENV_FILE

    kv = _env_dict(ENV_FILE)
    public = kv.get("VAPID_PUBLIC_KEY", "")
    assert public and len(vapid.decode_public_key(public)) == 65
    assert settings.vapid_public_key == public  # .env 值即运行值（未被内存改写漂移）
