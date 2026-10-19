"""VAPID 密钥生命周期（T-013；ops §7、constitution 一.7）。

- 首次运行：settings 两值缺失 → 生成 P-256 密钥对写回 .env（VAPID_PUBLIC_KEY=base64url(未压缩公钥点 65B)，
  VAPID_PRIVATE_KEY=base64url(d 32B)）；重启读回原值，**不重新生成**（订阅会因换 key 全部失效）。
- 公钥下发通道：设计契约 52 端点未含取 key 端点，经用户裁决（2026-10-19）新增只读
  GET /push/vapid-public-key，登记于 REGISTRY 变更日志（CR：契约 52→53）。
"""
from __future__ import annotations

import base64
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from app.config import ENV_FILE, settings

VAPID_PUBLIC_ENV = "VAPID_PUBLIC_KEY"
VAPID_PRIVATE_ENV = "VAPID_PRIVATE_KEY"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    pad = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + pad)


def generate_keypair() -> tuple[str, str]:
    """P-256 密钥对；公钥=未压缩点（0x04||X||Y，65B），私钥=d 定长 32B（Web Push 规范口径）。"""
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_raw = private_key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    d = private_key.private_numbers().private_value
    return _b64url(public_raw), _b64url(d.to_bytes(32, "big"))


def _upsert_env_lines(env_file: Path, values: dict[str, str]) -> None:
    """写回 .env：存在则替换、缺失则追加；其余行不动（含 COOKIE_SECRET）。"""
    lines = env_file.read_text(encoding="utf-8").splitlines()
    remaining = dict(values)
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in remaining:
            lines[i] = f"{key}={remaining.pop(key)}"
    lines.extend(f"{k}={v}" for k, v in remaining.items())
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if hasattr(env_file, "chmod"):
        import os

        if os.name != "nt":
            try:
                os.chmod(env_file, 0o600)
            except OSError:
                pass


def ensure_vapid_keys(env_file: Path | None = None) -> bool:
    """返回 True=本次新生成；False=已有密钥原样保留（重启不变，ops §7）。"""
    target = env_file if env_file is not None else ENV_FILE
    if settings.vapid_public_key and settings.vapid_private_key:
        return False
    public, private = generate_keypair()
    _upsert_env_lines(target, {VAPID_PUBLIC_ENV: public, VAPID_PRIVATE_ENV: private})
    # 同步内存态：Settings 在 import 期已读（当时为空），本轮运行立即可用
    settings.vapid_public_key = public
    settings.vapid_private_key = private
    return True


def decode_public_key(value: str) -> bytes:
    """供自检/测试：base64url → 65B 未压缩点。"""
    return _b64url_decode(value)


__all__ = ["ensure_vapid_keys", "generate_keypair", "decode_public_key", "VAPID_PUBLIC_ENV", "VAPID_PRIVATE_ENV"]
