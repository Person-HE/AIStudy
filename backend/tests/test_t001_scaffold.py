"""T-001 工程骨架与运行脚本 —— 验收测试。

覆盖 01-scaffold.md T-001 验收：
- data/ 三子目录自动生成
- 监听地址为 127.0.0.1（红线：禁 0.0.0.0）
- /api 命名空间存在（统一错误格式复验在 T-006 挂载全局 handler 后）
- 静态托管 + SPA fallback（frontend/dist 存在时返回壳页）
"""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import (
    DATA_DIR,
    FRONTEND_DIST,
    HOST,
    PORT,
    REPO_ROOT,
    app,
    ensure_data_dirs,
)


def test_ensure_data_dirs_creates_three_subdirs(tmp_path: Path) -> None:
    root = ensure_data_dirs(tmp_path / "data")
    assert (root / "files").is_dir()
    assert (root / "backups").is_dir()
    assert (root / "logs").is_dir()


def test_startup_creates_real_data_dirs() -> None:
    with TestClient(app):
        pass
    assert (DATA_DIR / "files").is_dir()
    assert (DATA_DIR / "backups").is_dir()
    assert (DATA_DIR / "logs").is_dir()


def test_listen_host_is_loopback_only() -> None:
    assert HOST == "127.0.0.1"
    assert PORT == 8787


def test_no_wildcard_bind_in_launch_scripts() -> None:
    for rel in (
        "backend/app/main.py",
        "run.bat",
        "start.bat",
        "frontend/vite.config.ts",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "0.0.0.0" not in text, rel


def test_api_namespace_returns_404() -> None:
    client = TestClient(app)
    assert client.get("/api/v1/nonexistent").status_code == 404


def test_spa_shell_and_fallback_when_dist_exists() -> None:
    client = TestClient(app)
    if not FRONTEND_DIST.is_dir():
        # 未构建时不挂载静态目录（main.py 条件挂载），壳路径 404、/api 仍 404
        assert client.get("/").status_code == 404
        assert client.get("/api/v1/nonexistent").status_code == 404
        return
    shell = client.get("/")
    assert shell.status_code == 200
    assert "text/html" in shell.headers["content-type"]
    # SPA fallback：未知前端路由回壳页
    assert client.get("/some/unknown/spa/route").status_code == 200
    # 关键边界：/api 前缀不被 fallback 吞掉（T-001 实测发现的缺陷回归测）
    assert client.get("/api/v1/nonexistent").status_code == 404
