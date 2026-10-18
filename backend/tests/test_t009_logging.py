"""T-009 日志组件 —— 验收测试。

覆盖 01-scaffold.md T-009 验收：
- 请求后日志文件出现 JSON 行含 duration_ms（中间件落盘）
- 注入假密钥的 msg 被脱敏为 ***
- 超 14 天的假文件被清理
附带：sanitize 对 USER_DATA 区 / cookie 值脱敏；JSON 字段完整。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.core import logging as app_logging
from app.main import DATA_DIR, app


def _read_today_log(log_dir: Path) -> list[dict]:
    target = log_dir / f"app-{datetime.now(timezone.utc).strftime('%Y%m%d')}.log"
    if not target.exists():
        return []
    return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_request_log_contains_duration_ms(tmp_path: Path, monkeypatch):
    # 隔离日志目录：改 main.DATA_DIR 让 lifespan 把日志写进 tmp
    monkeypatch.setattr("app.main.DATA_DIR", tmp_path / "data")
    with TestClient(app):
        client = TestClient(app)
        client.get("/api/v1/jobs/999999")  # 触发 404 → JOB_NOT_FOUND #42
    log_dir = tmp_path / "data" / "logs"
    lines = _read_today_log(log_dir)
    assert lines, "未产生日志行"
    hit = next((l for l in lines if l.get("duration_ms") is not None), None)
    assert hit is not None, "日志缺少 duration_ms"
    assert hit["code"] == "JOB_NOT_FOUND"
    assert hit["level"] == "error"
    assert set(hit.keys()) >= {"time", "level", "code", "trace_id", "duration_ms", "msg"}
    assert "/api/v1/jobs/999999" in hit["msg"]


def test_sanitize_redacts_fake_api_key(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("app.config.settings.ai_api_key", "sk-TESTFAKEKEY123456")
    app_logging.set_log_dir(tmp_path)
    app_logging.log_event("info", 200, "call ai with sk-TESTFAKEKEY123456 done")
    lines = _read_today_log(tmp_path / "logs")
    assert lines
    raw = json.dumps(lines[0], ensure_ascii=False)
    assert "sk-TESTFAKEKEY123456" not in raw
    assert "***" in raw


def test_sanitize_redacts_user_data_and_cookie(tmp_path: Path):
    app_logging.set_log_dir(tmp_path)
    msg = "payload <<<USER_DATA>>>secret-content<<<END>>> cookie sid=abc.def.hmac token"
    app_logging.log_event("info", 200, msg)
    lines = _read_today_log(tmp_path / "logs")
    raw = json.dumps(lines[0], ensure_ascii=False)
    assert "secret-content" not in raw
    assert "sid=***" in raw
    assert "<<<USER_DATA>>>***<<<END>>>" in raw


def test_purge_old_logs_removes_only_expired(tmp_path: Path):
    app_logging.set_log_dir(tmp_path)
    old_date = (datetime.now(timezone.utc) - timedelta(days=20)).strftime("%Y%m%d")
    recent_date = datetime.now(timezone.utc).strftime("%Y%m%d")
    (tmp_path / "logs" / f"app-{old_date}.log").write_text("old\n", encoding="utf-8")
    (tmp_path / "logs" / f"app-{recent_date}.log").write_text("new\n", encoding="utf-8")
    removed = app_logging.purge_old_logs(retention_days=14)
    assert removed == 1
    assert not (tmp_path / "logs" / f"app-{old_date}.log").exists()
    assert (tmp_path / "logs" / f"app-{recent_date}.log").exists()


def test_purge_old_logs_boundary_keeps_exactly_14_days(tmp_path: Path):
    app_logging.set_log_dir(tmp_path)
    # 正好 14 天前：应保留（retention 语义为「超过 14 天」）
    boundary = (datetime.now(timezone.utc) - timedelta(days=14)).strftime("%Y%m%d")
    (tmp_path / "logs" / f"app-{boundary}.log").write_text("b\n", encoding="utf-8")
    assert app_logging.purge_old_logs(retention_days=14) == 0
    assert (tmp_path / "logs" / f"app-{boundary}.log").exists()
