"""成就/养成域 service（T-062）：exp 两源、等级阈值、三属性、八徽章（flows §7.1）。

- exp 恒两源：mastered → EXP_PER_POINT(10)；复习 kept → EXP_PER_KEEP(2)
  （decayed 不扣）；per_check/per_streak 等三源禁用（B11）。
- apply_exp(source, delta)：成长 tx（与学习 tx 分离——rule 4 学习/成长不连坐），
  upsert achievement → exp 累加 → while exp≥阈值: level+1 → 属性按公式重算
  （推导式非增量）→ 徽章逐枚判定（条件读 check_session/review_task/goal/
  learning_record 计数，去重只增不减）→ 返回 {level_up,badges_new,attributes}。
- 属性/徽章评估时机 = 检 complete / 复习 complete / 目标完成事件点（flows
  §7.1）；存储落在成长 tx（exp 失败仅记日志，稍后事件重算可补——接线见
  complete.py 与 grant_mastered_exp/grant_review_keep_exp）。
- GET /achievement：{level,exp,attributes:focus/memory/logic,badges:str[],
  progress,updated_at}（badges 为 id 字符串数组——契约；progress=B11 补项）。
- 徽章口径（B16 计数源，无历史事件表）：master/check_pass 用 check_session
  result=mastered 累计（跨衰减重考同计）；streak_7 用 learning_record day 口径
  （行为数据清除不影响，AC-011-2）；review_keep_20 用 review_task done+kept；
  goal_done 用 goal status=done。
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Final

from app.config.constants import (
    ATTRIBUTE_MAX,
    EXP_PER_KEEP,
    EXP_PER_POINT,
    FOCUS_PER_DAY,
    LEVEL_THRESHOLDS,
    LOGIC_PER_QUIZ,
    MAX_LEVEL,
    MEMORY_PER_POINT,
)
from app.core import db
from app.core import logging as app_logging

BADGE_IDS: Final[tuple[str, ...]] = (
    "first_master",
    "master_10",
    "master_50",
    "master_100",
    "streak_7",
    "check_pass_50",
    "review_keep_20",
    "goal_done",
)

_MASTER_BADGE_STEPS: Final[tuple[tuple[int, str], ...]] = (
    (1, "first_master"),
    (10, "master_10"),
    (50, "master_50"),
    (100, "master_100"),
)


def evaluate_badges(
    master_count: int,
    quiz_passed: int,
    streak_days: int,
    kept_count: int,
    goal_done_count: int,
) -> list[str]:
    """八枚徽章逐枚判定（阈值只增不减，flows §7.1 逐值）。"""
    earned: list[str] = []
    for threshold, badge in _MASTER_BADGE_STEPS:
        if master_count >= threshold:
            earned.append(badge)
    if streak_days >= 7:
        earned.append("streak_7")
    if quiz_passed >= 50:
        earned.append("check_pass_50")
    if kept_count >= 20:
        earned.append("review_keep_20")
    if goal_done_count >= 1:
        earned.append("goal_done")
    return [b for b in BADGE_IDS if b in earned]


def derive_attributes(master_count: int, quiz_passed: int, streak_days: int) -> dict[str, int]:
    """三属性推导（固定输入→固定输出，min 封顶——flows §7.1 公式逐值）。"""
    return {
        "memory": min(ATTRIBUTE_MAX, master_count * MEMORY_PER_POINT),
        "logic": min(ATTRIBUTE_MAX, quiz_passed * LOGIC_PER_QUIZ),
        "focus": min(ATTRIBUTE_MAX, streak_days * FOCUS_PER_DAY),
    }


def _progress(level: int, exp: float) -> float:
    if level >= MAX_LEVEL:
        return 1.0  # L10 封顶
    prev = 0 if level == 1 else LEVEL_THRESHOLDS[level - 2]
    nxt = LEVEL_THRESHOLDS[level - 1]
    return (exp - prev) / (nxt - prev)


def _streak_days(day_values: list[str]) -> int:
    """连续有学习记录天数：从最新 day 行向前数相邻日期链（learning_record 口径）。"""
    days = sorted({d for d in day_values if d})
    if not days:
        return 0
    cur = date.fromisoformat(days[-1])
    streak = 1
    for raw in reversed(days[:-1]):
        prior = date.fromisoformat(raw)
        if cur - prior == timedelta(days=1):
            streak += 1
            cur = prior
        else:
            break
    return streak


async def _profile_counts() -> tuple[int, int, int, int, int]:
    """徽章/属性条件读五计数：master/quiz-passed/streak/kept/goal_done。"""
    master = await db.scalar(
        "SELECT COUNT(*) FROM check_session WHERE user_id = :user_id "
        "AND result = 'mastered' AND deleted_at IS NULL",
        {},
    )
    quiz = await db.scalar(
        "SELECT COUNT(*) FROM check_session WHERE user_id = :user_id "
        "AND result = 'mastered' AND mode = 'quiz' AND deleted_at IS NULL",
        {},
    )
    kept = await db.scalar(
        "SELECT COUNT(*) FROM review_task WHERE user_id = :user_id "
        "AND status = 'done' AND result = 'kept' AND deleted_at IS NULL",
        {},
    )
    goal_done = await db.scalar(
        "SELECT COUNT(*) FROM goal WHERE user_id = :user_id "
        "AND status = 'done' AND deleted_at IS NULL",
        {},
    )
    day_rows = await db.q(
        "SELECT period_value FROM learning_record WHERE user_id = :user_id "
        "AND period_type = 'day' AND deleted_at IS NULL",
        {},
    )
    streak = _streak_days([r["period_value"] for r in day_rows])
    return int(master or 0), int(quiz or 0), streak, int(kept or 0), int(goal_done or 0)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def apply_exp(source: str, delta: float) -> dict[str, Any]:
    """成长账（tx 分离）：exp 两源累加→升级→属性重算→徽章去重授予。"""
    async with db.tx():
        now = _utc_now()
        row = await db.q_one(
            "SELECT id, level, exp FROM achievement "
            "WHERE user_id = :user_id AND deleted_at IS NULL",
            {},
        )
        if row is None:
            cur = await db.execute(
                "INSERT INTO achievement (user_id, level, exp, attributes, badges, "
                "progress, created_at, updated_at) "
                "VALUES (:user_id, 1, 0, '{}', '[]', 0, :now, :now)",
                {"now": now},
            )
            aid = cur.lastrowid
            level, exp = 1, 0.0
        else:
            aid = row["id"]
            level, exp = int(row["level"]), float(row["exp"])

        exp = float(exp + delta)
        old_level = level
        while level - 1 < len(LEVEL_THRESHOLDS) and exp >= LEVEL_THRESHOLDS[level - 1]:
            level += 1
        level_up = level > old_level

        master_count, quiz_passed, streak, kept, goal_done = await _profile_counts()
        attributes = derive_attributes(master_count, quiz_passed, streak)
        held_raw = await db.scalar(
            "SELECT badges FROM achievement WHERE id = :aid AND user_id = :user_id",
            {"aid": aid},
        )
        held = json.loads(held_raw) if held_raw else []
        if not isinstance(held, list):
            held = []
        earned = evaluate_badges(master_count, quiz_passed, streak, kept, goal_done)
        badges_new = [b for b in earned if b not in held]
        badges = held + badges_new

        await db.execute(
            "UPDATE achievement SET level = :lv, exp = :ex, attributes = :at, "
            "badges = :bd, progress = :pr, updated_at = :now "
            "WHERE id = :aid AND user_id = :user_id",
            {
                "aid": aid,
                "lv": level,
                "ex": exp,
                "at": json.dumps(attributes, ensure_ascii=False),
                "bd": json.dumps(badges),
                "pr": _progress(level, exp),
                "now": now,
            },
        )
    return {"level_up": level_up, "badges_new": badges_new, "attributes": attributes}


async def grant_mastered_exp(payload: dict[str, Any]) -> None:
    """exp 源① mastering（+10）：检判过后补账（学习 tx 后调用；失败仅日志不连坐）。"""
    try:
        await apply_exp("mastered", float(EXP_PER_POINT))
    except Exception as exc:  # rule 4：exp 失败不连坐学习数据
        app_logging.log_event(
            "error",
            "EXP_APPLY_FAILED",
            f"grant mastered exp failed: {type(exc).__name__}"[:300],
            **{"source": "mastered", "details": {"lp_id": payload.get("lp_id")}},
        )


async def grant_review_keep_exp(payload: dict[str, Any]) -> None:
    """exp 源② review kept（+2）→ T-074 复习 complete 后调用（同源隔离语义）。"""
    try:
        await apply_exp("review_keep", float(EXP_PER_KEEP))
    except Exception as exc:  # rule 4：不连坐复习数据
        app_logging.log_event(
            "error",
            "EXP_APPLY_FAILED",
            f"grant review exp failed: {type(exc).__name__}"[:300],
            **{"source": "review_keep", "details": {"lp_id": payload.get("lp_id")}},
        )


async def _row_to_body(row: dict[str, Any] | None) -> dict[str, Any]:
    if row is None:
        return {
            "level": 1,
            "exp": 0.0,
            "attributes": {"focus": 0, "memory": 0, "logic": 0},
            "badges": [],
            "progress": 0.0,
            "updated_at": None,
        }
    try:
        attributes = json.loads(row.get("attributes") or "{}")
        if not isinstance(attributes, dict):
            attributes = {}
    except (TypeError, ValueError):
        attributes = {}
    try:
        badges = json.loads(row.get("badges") or "[]")
        if not isinstance(badges, list):
            badges = []
    except (TypeError, ValueError):
        badges = []
    return {
        "level": int(row.get("level") or 1),
        "exp": float(row.get("exp") or 0.0),
        "attributes": attributes,
        "badges": badges,
        "progress": float(row.get("progress") or 0.0),
        "updated_at": row.get("updated_at"),
    }


async def get_achievement() -> dict[str, Any]:
    """GET /achievement（契约 §7；无行全默认结构，AC-011-2 单人天然隔离）。"""
    row = await db.q_one(
        "SELECT level, exp, attributes, badges, progress, updated_at FROM achievement "
        "WHERE user_id = :user_id AND deleted_at IS NULL",
        {},
    )
    return await _row_to_body(row)
