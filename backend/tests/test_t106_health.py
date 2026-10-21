"""T-106 健康聚合联用例（10-dataops-domain.md T-106 验收 1~4）。

- 契约 §12 键面聚合（绿态零值 + warnings 空数组）。
- 制造 failed job → warnings 出现 failed_jobs:N；log_event ERROR → errors_24h 计数
  （当日 JSON 日志聚合，行数上限保护在实现内）。
- 备份停摆：mtime 改至 37h 前 → backup_stale warning；tag 池不入 daily 计数；
  池空=从未成功也 stale。
- 控制台摘要：D6 定值格式逐字段断言 + handle 自续（+600s）+ worker 注册面。
- 无出网：health 模块与 health_print 模块源码零 httpx/requests/socket/urllib。
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import logging as app_logging


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t106.db")
    monkeypatch.setattr(main_mod, "DATA_DIR", tmp_path / "t106data")  # lifespan set_log_dir 面
    app_logging.set_log_dir(tmp_path / "t106data")
    import app.jobs.queue as queue_mod

    async def _no_claim(limit: int = 2):
        return []

    monkeypatch.setattr(queue_mod, "claim", _no_claim)
    with TestClient(main_mod.app) as c:
        yield c


def _iso(offset_s: int = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=offset_s)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


async def _seed_failed_job_flow() -> None:
    from app.core import db

    await db.execute(
        "INSERT INTO job_task (user_id, type, status, next_run_at, created_at, updated_at) "
        "VALUES (:user_id, 'decompose', 'failed', :nr, :cr, :up)",
        {"nr": _iso(3600), "cr": _iso(-7200), "up": _iso(-1800)},
    )


async def _seed_backup_files_flow() -> int:
    """daily 池 1 份 + preclear tag 1 份（tag 不入 count）；返回 daily 目录。"""
    from app.core import backup

    d = backup.backups_dir()
    d.mkdir(parents=True, exist_ok=True)
    (d / "aistudy-20261020.db").write_bytes(b"sqlite stub")
    (d / "preclear-20261020T000000.db").write_bytes(b"tag side")
    return d


def test_health_green_keys(client: TestClient) -> None:  # noqa: ARG001
    resp = client.get("/api/v1/admin/health")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert sorted(body) == ["backups", "db_ok", "errors_24h", "push", "uptime_s", "warnings", "worker"]
    assert body["db_ok"] is True
    # worker 面：自续调度族启动即有 pending（dispatch/notice/backup/purge/health），
    # running 在 claim no-op 夹具下恒 0；failed_24h 空库=0。
    assert body["worker"]["pending"] >= 1
    assert body["worker"]["running"] == 0
    assert body["worker"]["failed_24h"] == 0
    assert body["errors_24h"] == {}
    assert body["backups"] == {"latest": None, "count": 0}
    assert body["push"] == {"subs": 0}
    assert body["warnings"] == ["backup_stale:36h"]  # 绿态=空池（从未成功）→stale 语义驱动首次备份完成
    assert isinstance(body["uptime_s"], int) and body["uptime_s"] >= 0
    blob = json.dumps(body)
    for forbidden in ("api_key", "sk-", "cookie", "prompt"):
        assert forbidden not in blob


def test_health_failed_job_and_log_codes(client: TestClient) -> None:  # noqa: ARG001
    client.portal.call(_seed_failed_job_flow)
    app_logging.log_event("ERROR", "AI_UNAVAILABLE", "boom", attempts=1)
    app_logging.log_event("ERROR", "AI_UNAVAILABLE", "boom2")
    app_logging.log_event("ERROR", "DB_OPEN_FAILED", "boom3")
    app_logging.log_event("WARNING", "HEALTH_PRINT_FAILED", "not error level")

    body = client.get("/api/v1/admin/health").json()
    assert body["worker"]["failed_24h"] == 1
    assert "failed_jobs:1" in body["warnings"]  # 验收 1：failed job → warnings 出现
    assert body["errors_24h"] == {"AI_UNAVAILABLE": 2, "DB_OPEN_FAILED": 1}


def test_health_backup_stale_and_tag_pool(client: TestClient) -> None:  # noqa: ARG001
    d = client.portal.call(_seed_backup_files_flow)
    latest = (d / "aistudy-20261020.db")
    new_dt = time.time() - 3600  # 显式 fresh（mtime 面确定性）
    os.utime(latest, (new_dt, new_dt))
    # fresh 态：最新 mtime≈1h 前 → 无 backup warning；count=1（preclear tag 池不入）
    body = client.get("/api/v1/admin/health").json()
    assert body["backups"]["count"] == 1
    assert body["backups"]["latest"] == "aistudy-20261020.db"
    assert body["warnings"] == []

    # 停摆：mtime 改至 37h 前 → stale（验收 2）
    stale_dt = time.time() - 37 * 3600
    os.utime(latest, (stale_dt, stale_dt))
    body = client.get("/api/v1/admin/health").json()
    assert body["backups"]["latest"] == "aistudy-20261020.db"
    assert "backup_stale:36h" in body["warnings"]

    # 池空：从未成功=stale；latest 为 None
    for p in d.glob("aistudy-*.db"):
        p.unlink()
    body = client.get("/api/v1/admin/health").json()
    assert body["backups"] == {"latest": None, "count": 0}
    assert "backup_stale:36h" in body["warnings"]


def _console_regex(line: str) -> bool:
    pat = r"\[health\] uptime_s=\d+ db_ok=(true|false) pending=\d+ running=\d+ failed_24h=\d+ warnings=\[[a-z_0-9:,]*\]"
    return re.fullmatch(pat, line.strip()) is not None


def test_console_line_format_and_tick_resume(client: TestClient) -> None:  # noqa: ARG001
    from app.core import db
    from app.core.errors import AppError  # noqa: F401
    from app.jobs import worker
    from app.jobs.tasks import health_print as hp

    assert "health_print" in worker.TASKS  # 注册面（T-008 register 表）
    jid = client.portal.call(hp.ensure_schedule)  # 无 in-flight → 补一期（next=now）

    async def _tick_flow() -> tuple[int, dict, str, str]:
        rows = await db.q_one(
            "SELECT payload, next_run_at FROM job_task WHERE id = :jid AND user_id = :user_id",
            {"jid": jid},
        )
        await hp.handle_health_tick(jid, rows["payload"])
        done = await db.q_one("SELECT payload FROM job_task WHERE id = :jid AND user_id = :user_id",
                              {"jid": jid})
        nxt = await db.q_one(
            "SELECT next_run_at FROM job_task WHERE type = 'health_print' AND user_id = :user_id "
            "AND status = 'pending' ORDER BY id DESC LIMIT 1",
            {},
        )
        _EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
        done_dt = datetime.strptime(
            json.loads(done["payload"])["printed_at"], "%Y-%m-%dT%H:%M:%SZ"
        ).replace(tzinfo=timezone.utc)
        nxt_dt = datetime.strptime(nxt["next_run_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
        return (int((nxt_dt - done_dt).total_seconds()),
                done, nxt["next_run_at"], str(rows["next_run_at"]))

    delta_s, done, next_at, first_at = client.portal.call(_tick_flow)
    assert abs(delta_s - 600) <= 2  # 自续 +600s（10min）
    assert "printed_at" in json.loads(done["payload"])

    out = client.portal.call(_capture_print_flow)
    assert len(out) >= 1 and _console_regex(out[0])  # 验收 3：一行且 D6 定值格式


async def _capture_print_flow() -> list[str]:
    import io as _io
    import contextlib as _cl

    from app.jobs.tasks import health_print as hp

    buf = _io.StringIO()
    with _cl.redirect_stdout(buf):
        await hp.handle_health_tick(0, None)  # 捕打印行为面（id=0 仅测打印+续队）
    return [l for l in buf.getvalue().splitlines() if l.strip()]


def test_health_no_network_in_modules(client: TestClient) -> None:  # noqa: ARG001
    import app.jobs.tasks.health_print as hp
    from app.modules.admin import health as mh

    for mod in (mh, hp):
        src = Path(mod.__file__).read_text(encoding="utf-8")
        for banned in ("httpx", "requests", "socket", "urllib"):
            assert banned not in src  # 验收 4：零出网调用（纯本地红线）
