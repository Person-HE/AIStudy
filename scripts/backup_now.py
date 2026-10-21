"""T-104 CLI 封装（T-906 演练 a 端）：python scripts/backup_now.py [tag]。

- 数据目录：backend/app config settings.data_dir（默认 data）。
- 走 core.backup.create_backup（线程独立只读源——生产同一语义）。
- 输出：备份绝对路径（供 restore_backup.py / release-runbook）。
用法：backend\.venv\Scripts\python.exe -X utf8 scripts\backup_now.py [tag]
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import settings  # noqa: E402
from app.config.constants import BACKUP_MAX_KEEP  # noqa: E402
from app.core import backup  # noqa: E402
from app.core.db import close_db, open_db  # noqa: E402


def main() -> int:
    tag = sys.argv[1] if len(sys.argv) > 1 else backup.TAG_DAILY
    base = settings.data_dir
    db_file = base / "aistudy.db"
    if not db_file.exists():
        print(f"[backup_now] 数据库不存在：{db_file}（先启动服务完成迁移/建号）")
        return 1
    create = backup.create_backup(tag=tag, base_dir=base)

    async def run() -> Path:
        await open_db(db_file)
        try:
            return await create
        finally:
            await close_db()

    target = asyncio.run(run())
    rotate = backup.rotate_pool(target.parent, "aistudy-*.db" if tag == backup.TAG_DAILY else f"{tag}-*.db")
    print(f"[backup_now] ok {target}")
    print(f"[backup_now] rotated-out files this run={len(rotate)} (pool cap={BACKUP_MAX_KEEP})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
