"""Review domain query service (T-074): GET /reviews + GET /reviews/upcoming.

rule 1: query by due semantics filtering (B17 口径): today=due today (Asia/Shanghai calendar day
consistent with record boxed caliber T-061), overdue=past due not completed (due_at<now),
all=entire pending queue; no status=done semantics. Default due=today.
legal due param uses FastAPI Literal (422 #1 pipeline).
- rule 2: upcoming is a future-7-day window {items:[{lp_id, title, due_at}]} (due_at∈[now, +7d]);
homepage badge reuse.
- rule 4: items with no data = [] (never 404).
- Soft-deleted lp/tasks excluded (JOIN lp.deleted_at IS NULL)——acceptance 3.
- Response structure must match contract §8 field-by-field with no extra fields (rule 3's
  lp summary (title/summary) = re-learn surface (T-075 unified reuse lesson), backend items no brief).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from zoneinfo import ZoneInfo

from app.core import db

_ISO = "%Y-%m-%dT%H:%M:%SZ"

DueFilter = Literal["today", "overdue", "all"]

_BASE_SQL = (
    "SELECT t.id AS rid, t.lp_id, t.due_at, t.baseline_interval, t.ai_adjust, "
    "lp.title AS lp_title, lp.kp_id, kp.kb_id "
    "FROM review_task t "
    "JOIN learning_point lp ON lp.id = t.lp_id AND lp.deleted_at IS NULL "
    "JOIN knowledge_point kp ON kp.id = lp.kp_id AND kp.deleted_at IS NULL "
    "WHERE t.user_id = :user_id AND t.status = 'pending' AND t.deleted_at IS NULL "
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt(dt: datetime) -> str:
    return dt.strftime(_ISO)


def _today_window() -> tuple[str, str]:
    """Shanghai calendar day [00:00, 24:00) → ISO UTC interval (caliber consistent with T-061 boxed)."""
    sh = datetime.now(ZoneInfo("Asia/Shanghai"))
    start = sh.replace(hour=0, minute=0, second=0, microsecond=0)
    return _fmt(start), _fmt(start + timedelta(days=1))


async def list_tasks(due: DueFilter = "today") -> dict[str, Any]:
    """rule 1: redeem due semantics for items row-by-key contract body."""
    now = _fmt(_utc_now())
    sql = _BASE_SQL
    params: dict[str, Any] = {}
    if due == "today":
        start, end = _today_window()
        sql += "AND t.due_at >= :win_start AND t.due_at < :win_end "
        params["win_start"], params["win_end"] = start, end
    elif due == "overdue":
        sql += "AND t.due_at < :now "
        params["now"] = now
    # all：仅 status='pending' 基线（无 due 附加条件，B17 无 done 语义）
    sql += "ORDER BY t.due_at ASC"
    rows = await db.q(sql, params)
    return {
        "items": [
            {
                "review_task_id": int(r["rid"]),
                "lp": {"lp_id": int(r["lp_id"]), "title": r["lp_title"], "kb_id": int(r["kb_id"])},
                "due_at": r["due_at"],
                "baseline_interval": r["baseline_interval"],
                "ai_adjust": float(r["ai_adjust"]),
            }
            for r in rows
        ]
    }


async def upcoming() -> dict[str, Any]:
    """rule 2: 未来 7 天窗口（due_at ∈ [now, now+7d]）——首页徽标复用。"""
    now = _utc_now()
    up_to = _fmt(now + timedelta(days=7))
    rows = await db.q(
        _BASE_SQL + "AND t.due_at >= :now AND t.due_at <= :win_end ORDER BY t.due_at ASC",
        {"now": _fmt(now), "win_end": up_to},
    )
    return {
        "items": [
            {"lp_id": int(r["lp_id"]), "title": r["lp_title"], "due_at": r["due_at"]} for r in rows
        ]
    }
