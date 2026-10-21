"""从指定备份恢复数据库（T-906 演练 b 步）。

用法：backend\.venv\Scripts\python.exe -X utf8 scripts\restore_backup.py <backup_file> [--yes]
- 约束：恢复前要求目标 db 不存在（全空机器形态）或 --yes 显式覆盖（服务必须停着）。
- 恢复=row-copy（sqlite backup API 反向：把备份文件全库拷入新 db；随后 integrity check）。
- 恢复后 data/backups 池不动（备份不被吞噬）。
"""
from __future__ import annotations

import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import settings  # noqa: E402


def restore(backup_file: Path, target: Path, force: bool) -> int:
    if target.exists() and not force:
        print(f"[restore] 拒绝覆盖现有库 {target}（全空机器形态才直接恢复；覆盖请加 --yes 且停服）")
        return 1
    target.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(backup_file)
    dst = sqlite3.connect(target)
    src.backup(dst)
    dst.commit()
    integrity = dst.execute("PRAGMA integrity_check").fetchone()[0]
    n_user = dst.execute("SELECT COUNT(*) FROM user").fetchone()[0]
    n_behavior = dst.execute("SELECT COUNT(*) FROM behavior_event").fetchone()[0]
    n_record = dst.execute("SELECT COUNT(*) FROM learning_record").fetchone()[0]
    dst.close()
    src.close()
    print(f"[restore] ok {backup_file} -> {target}")
    print(f"[restore] integrity={integrity} user={n_user} behavior_event={n_behavior} learning_record={n_record}")
    return 0 if integrity == "ok" else 1


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    backup_file = Path(sys.argv[1]).resolve()
    force = "--yes" in sys.argv
    target = settings.data_dir / "aistudy.db"
    return restore(backup_file, target, force)


if __name__ == "__main__":
    raise SystemExit(main())
