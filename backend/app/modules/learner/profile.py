"""learner profile（S1）：GET /learner/profile 画像（纯规则聚合，无 LLM）。

- 数据源（全部经 service，一.14）：records.service.get_record（日/周聚合）、
  events.service.read_recent_events(1440)（24h 行为计数）、本域 state_snapshot 最新会话态。
- 画像=短标签（≤6 枚）+ 聚合指标 + 依据口径键面——只存数值与标签，零正文（rule 7 v2）。
- 刷新口径（显式副作用，一.16 文档化）：无画像行、或 updated_at 距今 >24h（天级）才
  重算并 upsert（单行 unique 索引）；24h 内重复 GET 零写（refreshed=false）。
- 标签规则（定值常量，S1 非调节面）：
    行为：24h 事件 ≥100→高频活跃 / ≥10→平稳参与 / 其余→低频静默
    检验：周检次 ≥3 且周通过率 ≥0.8→检验扎实；周检次 =0→待检验
    投入：当日学习分钟 ≥30→长时投入
    会话态：flow→易入专注 / frustrated→需陪伴 / distracted→易分心（取最新快照）
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.core import db
from app.modules import records as records_service_mod
from app.modules.events import service as events_service

_CST = ZoneInfo("Asia/Shanghai")
_ISO = "%Y-%m-%dT%H:%M:%SZ"
_REFRESH_S = 24 * 3600
_TAGS_MAX = 6

_T_ACTIVE_HIGH = 100
_T_ACTIVE_MID = 10
_T_CHECKS_SOLID = 3
_T_PASS_SOLID = 0.8
_T_STUDY_MIN = 30

_STATE_TAGS = {"flow": "易入专注", "frustrated": "需陪伴", "distracted": "易分心"}


def _cst_now() -> datetime:
    return datetime.now(tz=_CST)


def _cst_week_label(dt: datetime) -> str:
    iso = dt.date().isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


async def _latest_state_tag() -> str | None:
    row = await db.q_one(
        "SELECT session_state FROM state_snapshot "
        "WHERE user_id = :user_id AND deleted_at IS NULL ORDER BY id DESC LIMIT 1",
        {},
    )
    return _STATE_TAGS.get(row["session_state"]) if row else None


async def _compute() -> dict[str, Any]:
    """聚合计算（只读三源 → 标签/指标/依据）。"""
    now = _cst_now()
    day = await records_service_mod.service.get_record("day", now.date().isoformat())
    week = await records_service_mod.service.get_record("week", _cst_week_label(now))
    events = await events_service.read_recent_events(24 * 60)
    metrics = {
        "study_minutes_day": int(day["study_minutes"]),
        "points_mastered_week": int(week["points_mastered"]),
        "checks_done_week": int(week["checks_done"]),
        "check_pass_rate_week": round(float(week["check_pass_rate"]), 4),
        "events_24h": len(events),
        "focus_losses_24h": sum(1 for e in events if e["event_type"] == "focus_loss"),
    }
    tags: list[str] = []
    if metrics["events_24h"] >= _T_ACTIVE_HIGH:
        tags.append("高频活跃")
    elif metrics["events_24h"] >= _T_ACTIVE_MID:
        tags.append("平稳参与")
    else:
        tags.append("低频静默")
    if metrics["checks_done_week"] >= _T_CHECKS_SOLID and metrics["check_pass_rate_week"] >= _T_PASS_SOLID:
        tags.append("检验扎实")
    elif metrics["checks_done_week"] == 0:
        tags.append("待检验")
    if metrics["study_minutes_day"] >= _T_STUDY_MIN:
        tags.append("长时投入")
    state_tag = await _latest_state_tag()
    if state_tag:
        tags.append(state_tag)
    return {
        "tags": tags[:_TAGS_MAX],
        "metrics": metrics,
        "basis": {
            "sources": ["records/day", "records/week", "behavior/24h", "state/latest"],
            "computed_at": datetime.now(timezone.utc).strftime(_ISO),
        },
    }


def _is_stale(row: dict[str, Any], now: datetime) -> bool:
    """无行 / updated_at 缺失 / 距今 >24h → 需刷新。"""
    raw = row.get("updated_at")
    if not raw:
        return True
    try:
        prev = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return True
    return (now - prev).total_seconds() > _REFRESH_S


async def get_profile() -> dict[str, Any]:
    """GET /learner/profile：24h 内读存量（零写），过期/无行才重算 upsert（单行）。"""
    now = _cst_now()
    row = await db.q_one(
        "SELECT id, tags, metrics, basis, updated_at FROM learner_profile "
        "WHERE user_id = :user_id AND deleted_at IS NULL ORDER BY id DESC LIMIT 1",
        {},
    )
    if row is not None and not _is_stale(row, now):
        return {
            "tags": json.loads(row["tags"]) if row["tags"] else [],
            "metrics": json.loads(row["metrics"]) if row["metrics"] else {},
            "basis": json.loads(row["basis"]) if row["basis"] else {},
            "updated_at": row["updated_at"],
            "refreshed": False,
        }
    computed = await _compute()
    now_utc = datetime.now(timezone.utc).strftime(_ISO)
    async with db.tx():
        if row is None:
            await db.execute(
                "INSERT INTO learner_profile (user_id, tags, metrics, basis, created_at, updated_at) "
                "VALUES (:user_id, :tags, :metrics, :basis, :now, :now)",
                {
                    "tags": json.dumps(computed["tags"], ensure_ascii=False),
                    "metrics": json.dumps(computed["metrics"], ensure_ascii=False),
                    "basis": json.dumps(computed["basis"], ensure_ascii=False),
                    "now": now_utc,
                },
            )
        else:
            await db.execute(
                "UPDATE learner_profile SET tags = :tags, metrics = :metrics, basis = :basis, "
                "updated_at = :now WHERE id = :id AND user_id = :user_id AND deleted_at IS NULL",
                {
                    "id": row["id"],
                    "tags": json.dumps(computed["tags"], ensure_ascii=False),
                    "metrics": json.dumps(computed["metrics"], ensure_ascii=False),
                    "basis": json.dumps(computed["basis"], ensure_ascii=False),
                    "now": now_utc,
                },
            )
    return {**computed, "updated_at": now_utc, "refreshed": True}
