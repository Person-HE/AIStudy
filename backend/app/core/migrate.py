"""版本化 SQL 迁移框架（T-003）。

规则：按文件名升序执行 migrations/*.sql，已执行的（记录在 schema_migrations）跳过；
单文件内多语句顺序执行；每个已应用文件记一行。SQLite 开 WAL；连接侧 PRAGMA
foreign_keys=ON 由 data 层（T-004）保证，本模块迁移时也临时开启以校验建表期引用。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"

_SCHEMA_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    name        TEXT PRIMARY KEY,
    applied_at  TEXT NOT NULL
);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_migrations(db_path: Path, migrations_dir: Path | None = None) -> list[str]:
    """执行全部未应用的迁移，返回本次应用的文件名列表（二次调用应为空=幂等）。"""
    mdir = migrations_dir if migrations_dir is not None else MIGRATIONS_DIR
    files = sorted(mdir.glob("*.sql"))
    applied_here: list[str] = []

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute(_SCHEMA_TABLE)
        done = {row[0] for row in conn.execute("SELECT name FROM schema_migrations")}
        for f in files:
            if f.name in done:
                continue
            sql = f.read_text(encoding="utf-8")
            conn.executescript(sql)
            conn.execute(
                "INSERT INTO schema_migrations (name, applied_at) VALUES (?, ?)",
                (f.name, _now_iso()),
            )
            conn.commit()
            applied_here.append(f.name)
        return applied_here
    finally:
        conn.close()
