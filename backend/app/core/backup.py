"""T-104 自动备份核心：sqlite 在线安全拷贝 + 双池滚动（daily/preclear 各留 BACKUP_MAX_KEEP 份）。

- rule 1：`create_backup(tag)` 用 sqlite backup API（在线安全拷贝）落
  `data/backups/aistudy-{YYYYMMDD}.db`（tag=daily，同日幂等覆盖）或
  `{tag}-{YYYYMMDD}-HHMMSS.db`（其余 tag，逐次快照不覆盖）。
- rule 2：滚动按 mtime 每池独立——`aistudy-*.db` 池与 `{tag}-*.db` 池互不侵蚀
  （preclear 快照不被 daily 滚动误删）。
- rule 5：备份=DB-only（sqlite 文件自身，不含 data/files 二进制）——口径与
  「导出含路径」互补；.gitignore 已含 /data/，备份文件不入版本库。
- 原子落盘：先写 .part 临时文件（滚动与消费方只见完整文件）→ os.replace。
"""
from __future__ import annotations

import asyncio
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

from app.config import constants as C
from app.core import db

SH_TZ: Final = ZoneInfo("Asia/Shanghai")  # 备份日口径=上海时区（learning_record 同源）
TAG_DAILY: Final = "daily"
TAG_PRECLEAR: Final = "preclear"


def backups_dir(base_dir: Path | None = None) -> Path:
    """备份目录定位：缺省=当前库文件同侧 backups/（data/aistudy.db → data/backups）。

    测试 tmp 库自动同侧隔离（零触碰真 data/ 红线不断链）；显式 base_dir 仅测试构造用。
    """
    if base_dir is not None:
        return base_dir / "backups"
    anchor = db.db_path()
    if anchor is None:
        raise RuntimeError("data 层未初始化（open_db 未调用）——备份周期必须在 open_db 之后")
    return anchor.parent / "backups"


def daily_name(now: datetime) -> str:
    local = now.astimezone(SH_TZ)
    return f"aistudy-{local.strftime('%Y%m%d')}.db"


def tag_name(tag: str, now: datetime) -> str:
    local = now.astimezone(SH_TZ)
    return f"{tag}-{local.strftime('%Y%m%d-%H%M%S')}.db"


def backup_target(tag: str, now: datetime, base_dir: Path | None = None) -> Path:
    rule = daily_name(now) if tag == TAG_DAILY else tag_name(tag, now)
    return backups_dir(base_dir) / rule


def rotate_pool(directory: Path, glob_pattern: str, keep: int | None = None) -> list[Path]:
    """单池滚动：按 mtime 新→旧留 keep 份，其余删除（mtime 近似=文件名时间，测试可用 utime 钉住）。

    返回被删除文件列表；目录不存在/文件不足=无删除；keep 缺省=BACKUP_MAX_KEEP（R8 冻结）。
    """
    max_keep = keep if keep is not None else C.BACKUP_MAX_KEEP
    if not directory.is_dir():
        return []
    files = [p for p in directory.glob(glob_pattern) if p.is_file() and not p.name.endswith(".part")]
    files.sort(key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
    doomed = files[max(max_keep, 0):]
    for path in doomed:
        path.unlink()
    return doomed


async def create_backup(
    tag: str = TAG_DAILY,
    *,
    base_dir: Path | None = None,
    now: datetime | None = None,
) -> Path:
    """在线安全拷贝当前库到备份文件；daily 同日幂等覆盖、其余 tag 逐次快照。

    失败（IO/DB 异常）向上抛——由调用方分级：worker 退避 / T-102 清除降级。
    """
    stamp = now if now is not None else datetime.now(timezone.utc)
    directory = backups_dir(base_dir)
    directory.mkdir(parents=True, exist_ok=True)
    final = backup_target(tag, stamp, base_dir)
    tmp = final.with_suffix(final.suffix + ".part")
    if tmp.exists():
        tmp.unlink()  # 同日重复 tag 幂等：旧半成品直接废弃重写
    anchor = db.db_path()
    if anchor is None:
        raise RuntimeError("data 层未初始化（open_db 未调用）——备份周期必须在 open_db 之后")
    # 独立只读源连接 + to_thread：备份不占用 aiosqlite 主队列（无关挂死/无竞态），与在线写解耦
    src_str = str(anchor)
    tmp_str = str(tmp)

    def _sync_copy() -> None:
        src = sqlite3.connect(f"file:{src_str}?mode=ro", uri=True)
        dst = sqlite3.connect(tmp_str)
        try:
            src.backup(dst, pages=-1)  # 单次步≤全库一致快照（WAL 读并发，不锁写）
        finally:
            dst.close()
            src.close()

    await asyncio.to_thread(_sync_copy)
    os.replace(tmp, final)  # 原子替换：消费者只见完整文件
    # 逐池滚动：daily 池=aistudy-*；preclear 等其他 tag 各归各池（互不侵蚀）
    pool_pattern = "aistudy-*.db" if tag == TAG_DAILY else f"{tag}-*.db"
    rotate_pool(directory, pool_pattern)
    return final
