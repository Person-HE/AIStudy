"""T-104 自动备份单测：同日幂等覆盖（同一 daily 名不叠加）、双池滚动（daily 9→7、
preclear 池互不侵蚀）、sqlite backup API 在线并发写不损坏（integrity_check+页级一致）、
窗型 tick（错过补跑/同日幂等停跑/未到窗自续今日窗）、ensure 启动引导幂等+同日恢复、
失败上抛（worker 退避承接）、任务体注册面。

口径登记：备份默认目录由 settings.data_dir 锚定——测试统一 monkeypatch 到 tmp_path
（真库/真 data/ 零触碰红线）；冻钟走任务模块 _now_cst seam（与 T-092 同法）。
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from functools import partial
from typing import Any, Callable

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.config import constants as C


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t104.db")  # 备份目录自动同侧=tmp_path/backups
    import app.jobs.queue as queue_mod

    async def _no_claim(limit: int = 2):
        """本夹具禁 worker 抢队列：job 皆为测试直调（避免与直调 handle 并发争 .part）。"""
        return []

    monkeypatch.setattr(queue_mod, "claim", _no_claim)
    with TestClient(main_mod.app) as c:
        yield c


def _seed_row(client: TestClient) -> int:
    async def seed() -> int:
        from app.core import db

        cur = await db.admin_execute(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (1, 'kb-seed', '2026-10-21T00:00:00Z')",
            {},
        )
        return int(cur.lastrowid or 0)

    return client.portal.call(seed)  # type: ignore[union-attr]


def _backup_mod() -> Any:
    import app.jobs.tasks.backup as m

    return m


def _core_mod() -> Any:
    from app.core import backup as m

    return m


# ---------- core：create_backup 与双池滚动 ----------

def test_create_backup_daily_idempotent(tmp_path: Path, client: TestClient) -> None:  # noqa: ARG001
    B = _core_mod()
    root = tmp_path / "bk"
    p1 = client.portal.call(partial(B.create_backup, B.TAG_DAILY, base_dir=root))  # type: ignore[union-attr]
    p2 = client.portal.call(partial(B.create_backup, B.TAG_DAILY, base_dir=root))  # type: ignore[union-attr]
    assert p1 == p2
    pool = sorted((root / "backups").glob("aistudy-*.db"))
    assert [p.name for p in pool] == [p1.name]  # 同日同名不叠加
    assert list((root / "backups").glob("*.part")) == []  # 原子替换无半成品残留
    con = sqlite3.connect(p1)
    try:
        tabs = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        con.close()
    assert "knowledge_base" in tabs  # DB-only 完整文件（表结构随拷贝）


def test_rotate_pool_keeps_latest_7(tmp_path: Path) -> None:
    B = _core_mod()
    d = tmp_path / "backups"
    d.mkdir()
    names = []
    for i in range(9):
        p = d / f"aistudy-202609{i:02d}.db"
        p.write_bytes(b"f")
        os.utime(p, (1_000_000 + i, 1_000_000 + i))
        names.append(p.name)
    doomed = B.rotate_pool(d, "aistudy-*.db", C.BACKUP_MAX_KEEP)
    left = {p.name for p in d.glob("aistudy-*.db")}
    assert len(left) == 7
    assert left == set(names[2:])  # 留最新 7（mtime 序）
    assert {Path(p).name for p in doomed} == set(names[:2])


def test_preclear_pool_not_rotated_by_daily(tmp_path: Path, client: TestClient) -> None:  # noqa: ARG001
    B = _core_mod()
    d = tmp_path / "backups"
    d.mkdir(exist_ok=True)
    for i in range(9):
        p = d / f"preclear-202610{i:02d}-010000.db"
        p.write_bytes(b"f")
        os.utime(p, (2_000_000 + i, 2_000_000 + i))
    for i in range(9):
        p = d / f"aistudy-202609{i:02d}.db"
        p.write_bytes(b"f")
        os.utime(p, (3_000_000 + i, 3_000_000 + i))
    client.portal.call(partial(B.create_backup, B.TAG_DAILY, base_dir=tmp_path))  # type: ignore[union-attr]
    assert len(list(d.glob("aistudy-*.db"))) == 7  # daily 池 9 旧+1 新 → 滚到 7
    assert len(list(d.glob("preclear-*.db"))) == 9  # preclear 池独立不被侵蚀


def test_create_backup_online_concurrent_write(tmp_path: Path, client: TestClient) -> None:  # noqa: ARG001
    _seed_row(client)

    async def backup_during_write(root: Path) -> dict[str, Any]:
        import asyncio

        from app.core import backup as B
        from app.core import db

        src = asyncio.get_running_loop().create_task(B.create_backup("daily", base_dir=root))
        for i in range(30):
            await db.admin_execute(
                "INSERT INTO behavior_event (user_id, event_type, page_path, ts) "
                "VALUES (1, 'click', '/x', :ts)",
                {"ts": f"2026-10-21T00:00:{i:02d}Z"},
            )
        path = await src
        return {"path": path}

    B = _core_mod()
    out = client.portal.call(backup_during_write, tmp_path)  # type: ignore[union-attr]
    con = sqlite3.connect(out["path"])
    try:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        kb = con.execute("SELECT COUNT(*) FROM knowledge_base").fetchone()[0]
        be = con.execute("SELECT COUNT(*) FROM behavior_event").fetchone()[0]
    finally:
        con.close()
    assert kb == 1
    assert 0 <= be <= 30  # 并发窗页级快照一致性：文件不损坏（seed 行必入、批中行可含可不含）


# ---------- job：窗型 tick（错过补跑/同日幂等/未到窗） ----------

from zoneinfo import ZoneInfo

_SH = ZoneInfo("Asia/Shanghai")
_FROZEN_LATE = datetime(2026, 10, 21, 20, 0, 0, tzinfo=_SH)   # 上海 20:00 → 窗已过 → 补跑
_FROZEN_EARLY = datetime(2026, 10, 21, 1, 0, 0, tzinfo=_SH)  # 上海 01:00 → 未到窗 → 自续今日窗


def _run_tick_in_window(client: TestClient, frozen: datetime) -> dict[str, Any]:
    import json

    import app.jobs.queue as queue_mod
    import app.jobs.tasks.backup as m_mod
    from app.core import db
    from app.jobs.types import JobType

    async def flow() -> dict[str, Any]:
        jid = await queue_mod.enqueue(JobType.BACKUP.value, {})
        await m_mod.handle_backup_tick(jid, {})  # 直调（与 worker 后台 claim 脱扰，同 T-092 _tick 法）
        row = await db.q_one(
            "SELECT payload FROM job_task WHERE id = :jid AND user_id = :user_id",
            {"jid": jid},
        )
        return {"jid": jid, "payload": json.loads(row["payload"]) if row and row["payload"] else {}}

    saved = m_mod._now_cst  # noqa: SLF001 — freeze seam（同 T-092 测试法）
    m_mod._now_cst = lambda: frozen  # type: ignore[assignment]
    try:
        return client.portal.call(flow)  # type: ignore[union-attr]
    finally:
        m_mod._now_cst = saved  # type: ignore[method-assign]


def test_tick_missed_window_catches_up(tmp_path: Path, client: TestClient) -> None:  # noqa: ARG001
    out = _run_tick_in_window(client, _FROZEN_LATE)
    assert out["payload"]["last_success_date"] == "2026-10-21"  # 上海日=冻钟当日
    backups = list((tmp_path / "backups").glob("aistudy-*.db"))
    assert len(backups) == 1
    # 同日再 tick（窗判定）不重跑、自续明日窗（03:00..03:05 上海）
    out2 = _run_tick_in_window(client, _FROZEN_LATE)
    assert len(list((tmp_path / "backups").glob("aistudy-*.db"))) == 1  # 幂等不叠加
    nf = datetime.fromisoformat(out2["payload"]["next_fire_utc"].replace("Z", "+00:00"))
    nf_sh = nf.astimezone(timezone(timedelta(hours=8)))
    assert nf_sh.date() == datetime(2026, 10, 22).date()
    assert nf_sh.hour == 3 and nf_sh.minute <= 5  # 03:00±5min 窗口


def test_tick_before_window_schedules_today(tmp_path: Path, client: TestClient) -> None:  # noqa: ARG001
    out = _run_tick_in_window(client, _FROZEN_EARLY)
    nf = datetime.fromisoformat(out["payload"]["next_fire_utc"].replace("Z", "+00:00"))
    nf_sh = nf.astimezone(timezone(timedelta(hours=8)))
    assert nf_sh.date() == datetime(2026, 10, 21).date()  # 今日窗
    assert nf_sh.hour == 3 and nf_sh.minute <= 5
    assert list((tmp_path / "backups").glob("aistudy-*.db")) == []  # 未跑


def test_tick_failure_propagates(monkeypatch: pytest.MonkeyPatch, client: TestClient) -> None:  # noqa: ARG001
    import app.jobs.queue as queue_mod
    import app.jobs.tasks.backup as m_mod
    from app.core import backup as B
    from app.jobs.types import JobType

    async def boom(*args: Any, **kwargs: Any) -> Path:
        raise RuntimeError("disk read-only")

    monkeypatch.setattr(B, "create_backup", boom)
    saved = m_mod._now_cst  # noqa: SLF001
    m_mod._now_cst = lambda: _FROZEN_LATE  # type: ignore[assignment]
    try:
        async def flow() -> None:
            jid = await queue_mod.enqueue(JobType.BACKUP.value, {})
            with pytest.raises(RuntimeError):
                await m_mod.handle_backup_tick(jid, {})

        client.portal.call(flow)  # type: ignore[union-attr]
    finally:
        m_mod._now_cst = saved  # type: ignore[method-assign]


def test_ensure_schedule_idempotent(client: TestClient) -> None:  # noqa: ARG001
    import app.jobs.tasks.backup as m_mod

    async def flow() -> dict[str, int]:
        jid1 = await m_mod.ensure_schedule()
        jid2 = await m_mod.ensure_schedule()
        return {"j1": jid1, "j2": jid2}

    out = client.portal.call(flow)  # type: ignore[union-attr]
    assert out["j1"] == out["j2"]  # 二连 ensure 幂等：已有 in-flight（j1）不另补一期


def test_worker_registration_face() -> None:
    import app.jobs.tasks.backup as m
    from app.jobs import worker
    from app.jobs.types import JobType

    assert worker.TASKS.get(JobType.BACKUP.value) is m.handle_backup_tick
