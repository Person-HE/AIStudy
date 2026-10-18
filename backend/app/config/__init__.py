"""配置层（T-002）：环境配置加载 + .env 首运行引导。

- 环境项仅 .env.example 所列（AI_BACKEND/AI_API_KEY/AI_BASE_URL/DATA_DIR/PORT/VAPID 两项）；
  业务参数一律不进本类（R8 冻结在 app.config.constants）。
- 首次运行：.env 不存在 → 复制 example + 生成随机 COOKIE_SECRET 写入（T-005 签名 cookie 用）。
- 注：任务件写 `config.py`+`config/constants.py` 为同名冲突形态，落地为包 `app/config/`，
  import 名 `app.config` 唯一（登记于 REGISTRY 变更日志）。
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]  # backend/app/config/__init__.py → 仓库根
ENV_EXAMPLE = REPO_ROOT / ".env.example"
ENV_FILE = REPO_ROOT / ".env"

COOKIE_SECRET_BITS = 32  # secrets.token_hex(32) → 64 位十六进制


class Settings(BaseSettings):
    """仅环境级配置；业务参数在 constants 冻结，不在此提供入口。"""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ai_backend: Literal["CLOUD", "LOCAL"] = "CLOUD"
    ai_api_key: str = ""
    ai_base_url: str = ""
    ai_model: str = "gpt-4o-mini"  # 仅 AI 后端模型标识（环境级，非业务参数）
    data_dir: Path = REPO_ROOT / "data"
    port: int = 8787
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    cookie_secret: str = ""

    @field_validator("data_dir", mode="before")
    @classmethod
    def _blank_data_dir_uses_default(cls, v: object) -> object:
        # .env 里 `DATA_DIR=` 空值时回落默认 <repo>/data，而不是当前目录
        if v is None or (isinstance(v, str) and not v.strip()):
            return str(REPO_ROOT / "data")
        return v


def ensure_env_file(env_file: Path | None = None, example: Path | None = None) -> Path:
    """首运行引导：.env 缺失则复制 .env.example 并追加随机 COOKIE_SECRET（T-002 规则 4）。"""
    target = env_file if env_file is not None else ENV_FILE
    source = example if example is not None else ENV_EXAMPLE
    if target.exists():
        return target
    lines = source.read_text(encoding="utf-8").splitlines()
    lines.append(f"COOKIE_SECRET={secrets.token_hex(COOKIE_SECRET_BITS)}")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _harden_perms(target)
    return target


def _harden_perms(path: Path) -> None:
    """密钥文件 0600；Windows 无 POSIX 权限位，跳过（T-005 规则 5 同口径）。"""
    if os.name == "nt":
        return
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


ensure_env_file()
settings = Settings()
