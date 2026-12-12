"""plans 服务（T-025；契约 §3、flows §3 注、domain-model §2 checklist_item_lp）。

映射表（02-ding-domain.md T-025 业务规则→实现位置）：
- 规则 1 GET /today → get_today()：date=服务器当日；items 仅取 decompose=ready 目标当日切片
  （item 按 checklist_item 顺序、points 按 checklist_item_lp.order_index——非 plan_kp，B4）；
  未 ready 目标不进 items，其状态经 goals[] 数组回传（用户裁定 2026-10-19：契约 §3 注
  「空列表+decompose.status」的载体，表格 {date,items} 之外的扩展键）；无 plan→items=[] 200。
- 规则 2 GET /plans?week='YYYY-Www' → list_plans()：ISO 周→周一 week_start 精确匹配，
  非法格式→422 #1（VALIDATION_ERROR）；缺省返回全部周。
- 规则 3 PATCH /checklist-items/{id} → patch_checklist_item()：body {done:bool}；
  幂等（同值直返不重复触发钩子）；不存在→404 RESOURCE_NOT_FOUND(#2，CHECKLIST_NOT_FOUND
  复用 B13#4)；翻转时调 on_checklist_changed() 钩子；无 checklist 锁（B13#5）。
- 规则 4 KP 级联（T-054）与自动 done 走同一钩子——本任务提供空实现占位。
- 规则 5 严格按契约字段输出，无 session_today 等附加计数。
- decompose 推导复用 goals service（同一 T-023 规则 3 口径，避免双实现漂移）。
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.goals.service import _decompose_of, _latest_decompose_jobs

_WEEK_RE = re.compile(r"^(\d{4})-W(\d{2})$")


def _today_iso() -> str:
    """服务器当日（验收"跨日不串"单测经 monkeypatch 固定本函数）。"""
    return datetime.now(timezone.utc).date().isoformat()


def on_checklist_changed(checklist_item_id: int, done: bool) -> None:
    """日清单变更钩子（T-062 填充统计联动；T-054 KP 级联复用同一入口）。

    本任务为空实现占位——规则 3 只要求"翻转时调钩子"，钩子语义归后续域任务。
    """
    return None


async def get_today() -> dict[str, Any]:
    today = _today_iso()
    goals = await db.q(
        "SELECT id, status FROM goal WHERE user_id = :user_id AND deleted_at IS NULL ORDER BY id",
        {},
    )
    latest = await _latest_decompose_jobs()
    goal_states = {
        g["id"]: _decompose_of(latest.get(g["id"])) for g in goals if g["status"] == "active"
    }
    ready_ids = {gid for gid, d in goal_states.items() if d["status"] == "ready"}

    items: list[dict[str, Any]] = []
    if ready_ids:
        rows = await db.q(
            "SELECT ci.id AS checklist_item_id, ci.done, lp.goal_id AS goal_id "
            "FROM checklist_item ci "
            "JOIN plan p ON p.id = ci.plan_id AND p.user_id = :user_id "
            "JOIN learning_path lp ON lp.id = p.path_id AND lp.user_id = :user_id "
            "WHERE ci.date = :date AND ci.deleted_at IS NULL "
            "ORDER BY ci.id",
            {"date": today},
        )
        rows = [r for r in rows if r["goal_id"] in ready_ids]
        for r in rows:
            points = await db.q(
                "SELECT lpt.id AS lp_id, lpt.title, lpt.est_minutes, lpt.status, kp.kb_id "
                "FROM checklist_item_lp cil "
                "JOIN learning_point lpt ON lpt.id = cil.learning_point_id AND lpt.user_id = :user_id "
                "JOIN knowledge_point kp ON kp.id = lpt.kp_id AND kp.user_id = :user_id "
                "WHERE cil.checklist_item_id = :ci AND lpt.deleted_at IS NULL "
                "ORDER BY cil.order_index",
                {"ci": r["checklist_item_id"]},
            )
            items.append(
                {
                    "checklist_item_id": r["checklist_item_id"],
                    "done": bool(r["done"]),
                    "points": [
                        {
                            "lp_id": p["lp_id"],
                            "title": p["title"],
                            "est_minutes": p["est_minutes"],
                            "status": p["status"],
                            "kb_id": p["kb_id"],
                        }
                        for p in points
                    ],
                }
            )
    return {
        "date": today,
        "items": items,
        "goals": [{"goal_id": gid, "decompose": d} for gid, d in goal_states.items()],
    }


async def list_plans(week: str | None) -> list[dict[str, Any]]:
    week_start: str | None = None
    if week is not None:
        m = _WEEK_RE.match(week)
        if not m:
            raise AppError(
                ErrorCode.VALIDATION_ERROR, details={"field": ["week: 需 'YYYY-Www' 格式"]}
            )
        year, wk = int(m.group(1)), int(m.group(2))
        try:
            week_start = date.fromisocalendar(year, wk, 1).isoformat()  # ISO 周的周一
        except ValueError:
            raise AppError(
                ErrorCode.VALIDATION_ERROR, details={"field": ["week: ISO 周不合法"]}
            ) from None
    if week_start is None:
        rows = await db.q(
            "SELECT p.id AS plan_id, p.path_id, p.week_start, "
            "(SELECT COUNT(*) FROM checklist_item ci WHERE ci.plan_id = p.id "
            " AND ci.user_id = :user_id AND ci.deleted_at IS NULL) AS checklist_count "
            "FROM plan p WHERE p.user_id = :user_id AND p.deleted_at IS NULL ORDER BY p.week_start",
            {},
        )
    else:
        rows = await db.q(
            "SELECT p.id AS plan_id, p.path_id, p.week_start, "
            "(SELECT COUNT(*) FROM checklist_item ci WHERE ci.plan_id = p.id "
            " AND ci.user_id = :user_id AND ci.deleted_at IS NULL) AS checklist_count "
            "FROM plan p WHERE p.user_id = :user_id AND p.deleted_at IS NULL AND p.week_start = :w "
            "ORDER BY p.week_start",
            {"w": week_start},
        )
    return [dict(r) for r in rows]


async def patch_checklist_item(item_id: int, done: bool) -> dict[str, Any]:
    row = await db.q_one(
        "SELECT id, done FROM checklist_item WHERE id = :cid AND user_id = :user_id "
        "AND deleted_at IS NULL",
        {"cid": item_id},
    )
    if row is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"checklist_item_id": item_id})
    if bool(row["done"]) != done:  # 幂等：同值不重复写、不重复触发钩子（验收"计数+1 不+2"）
        await db.execute(
            "UPDATE checklist_item SET done = :d WHERE id = :cid AND user_id = :user_id",
            {"d": 1 if done else 0, "cid": item_id},
        )
        on_checklist_changed(item_id, done)
    return {"checklist_item_id": row["id"], "done": done}


async def get_week_progress() -> dict[str, Any]:
    """当周 checklist 完成率聚合（S6 replan 提案数据源；只读单查询，一.14 读口）。

    周口径同 records（CST 周一为界）；date 列为 CST ISO 日期。total=当周有效项数
    （含已完成）；done=已完成数。无任何项 → total=0（调用方以 total 判信号有效）。
    """
    today = datetime.now(tz=ZoneInfo("Asia/Shanghai")).date()
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    row = await db.q_one(
        "SELECT COUNT(*) AS total, COALESCE(SUM(done), 0) AS done FROM checklist_item "
        "WHERE user_id = :user_id AND date >= :d0 AND date <= :d1 AND deleted_at IS NULL",
        {"d0": monday.isoformat(), "d1": sunday.isoformat()},
    )
    total = int(row["total"]) if row else 0
    done = int(row["done"]) if row else 0
    return {"total": total, "done": done, "week_start": monday.isoformat()}


__all__ = ["get_today", "list_plans", "patch_checklist_item", "on_checklist_changed", "get_week_progress"]
