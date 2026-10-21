"""结构化 JSON 日志（T-009 规则 1/2/3；ops §8；constitution 一.5/二.5）。

- 按天滚动：logs/app-YYYYMMDD.log，每行一条 JSON（time/level/code/trace_id/duration_ms/msg）。
- 启动清理 14 天前的日志文件（按文件名日期，不解析内容）。
- 脱敏：msg/details 不得含 AI_API_KEY、cookie 值、USER_DATA 区内容（统一 sanitize 过滤）。
- 边界：本模块只负责落盘，不含监控查询（T-106）。
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from app.config import settings

_RETENTION_DAYS = 14

# USER_DATA 区脱敏：<<<USER_DATA>>>...<<<END>>> 中间内容替换为 ***
_USER_DATA_RE = re.compile(r"<<<USER_DATA>>>[\s\S]*?<<<END>>>")
# cookie 值脱敏：sid=xxxx 替换为 sid=***
_SID_RE = re.compile(r"\bsid=[^;\s]+")

_LOG_DIR: Optional[Path] = None


def set_log_dir(data_dir: Path) -> Path:
    """显式设置日志目录（测试可注入临时目录）；返回实际目录。"""
    global _LOG_DIR
    _LOG_DIR = Path(data_dir) / "logs"
    _LOG_DIR.mkdir(parents=True, exist_ok=True)
    return _LOG_DIR


def _resolve_log_dir() -> Path:
    if _LOG_DIR is None:
        set_log_dir(settings.data_dir)
    assert _LOG_DIR is not None
    return _LOG_DIR


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _today_log_path() -> Path:
    return _resolve_log_dir() / f"app-{datetime.now(timezone.utc).strftime('%Y%m%d')}.log"


def today_log_path() -> Path:
    """当日日志文件路径（T-106 错误码计数聚合读取面；仅读不写）。"""
    return _today_log_path()


def sanitize(value: Any) -> Any:
    """脱敏：密钥/cookie/USER_DATA 统一过滤；dict/list 递归；其余原样。"""
    if isinstance(value, str):
        text = _USER_DATA_RE.sub("<<<USER_DATA>>>***<<<END>>>", value)
        key = getattr(settings, "ai_api_key", None)
        if key:
            text = text.replace(key, "***")
        secret = getattr(settings, "cookie_secret", None)
        if secret:
            text = text.replace(secret, "***")
        text = _SID_RE.sub("sid=***", text)
        return text
    if isinstance(value, dict):
        return {k: sanitize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    return value


def log_event(
    level: str,
    code: Any,
    msg: str,
    *,
    trace_id: Optional[str] = None,
    duration_ms: Optional[float] = None,
    **details: Any,
) -> None:
    """写一条 JSON 日志行。msg 与 details 自动脱敏。"""
    record: dict[str, Any] = {
        "time": _utc_now(),
        "level": level,
        "code": code if isinstance(code, str) else getattr(code, "name", str(code)),
        "trace_id": trace_id or "",
        "duration_ms": duration_ms,
        "msg": sanitize(msg),
    }
    if details:
        record["details"] = sanitize(details)
    line = json.dumps(record, ensure_ascii=False)
    with _today_log_path().open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def purge_old_logs(retention_days: int = _RETENTION_DAYS, *, now: Optional[datetime] = None) -> int:
    """清理 retention_days 天前的日志文件（按文件名日期）。返回删除文件数。"""
    try:
        log_dir = _resolve_log_dir()
    except Exception:
        return 0
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=retention_days)
    cutoff_str = cutoff.strftime("%Y%m%d")
    removed = 0
    for p in log_dir.glob("app-*.log"):
        m = re.match(r"app-(\d{8})\.log", p.name)
        if m and m.group(1) < cutoff_str:
            p.unlink()
            removed += 1
    return removed


__all__ = ["set_log_dir", "log_event", "purge_old_logs", "sanitize", "today_log_path"]
