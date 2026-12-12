"""jobs/tasks/review_schedule（T-071）：复习任务生成（flows §8 基线序列调度）。

- schedule_first_review：T-054 判过 mastered 钩子（core/hooks registry）事务内触发
  → 该 lp 已有 pending 任务 no-op（幂等）；否则建首档 pending 任务：
  due_at=now+5min、baseline_interval='5m'、ai_adjust=1.0。
- on_review_complete(lp, result, ai_adjust)：T-073 复习完成事务内调用；
  lp 需带 lp_id 与 baseline_interval（调用方从当前 review_task 行带入）。
  kept → 档位后移一位（末档 30d 封顶循环，不回绕 5m）+ lp 需复习→已掌握
  （flows §2 kept 边，同事务）；decayed → 不迁移 lp（矩阵自环）+ 档位回退
  一档（最少 '5m'）。新任务 due_at=now+档位秒×ai_adjust（AI<1 即提前）。

订阅体禁再开 db.tx()——判过 emit 在判过事务内，本模块复用调用方连接
（constitution 一.15 同事务落账；registry 注释同口径）。
due_at 一律 ISO UTC（时间精度 rule 3；到期判定归 T-072 dispatch）。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import constants as C
from app.core import db, hooks
from app.core.status_machine import update_lp_status

_ISO = "%Y-%m-%dT%H:%M:%SZ"

_INTERVAL_SECONDS: dict[str, int] = dict(
    zip(C.FORGET_BASELINE_LABELS, C.FORGET_BASELINE_SECONDS)
)

_INSERT = (
    "INSERT INTO review_task (user_id, lp_id, due_at, baseline_interval, ai_adjust, "
    "status, result, created_at, completed_at, deleted_at) "
    "VALUES (:user_id, :lp_id, :due_at, :iv, :adj, 'pending', NULL, :now, NULL, NULL) "
    "RETURNING id, due_at, baseline_interval"
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


def _due_at(seconds: int, ai_adjust: float) -> str:
    return (
        datetime.now(timezone.utc) + timedelta(seconds=seconds * float(ai_adjust))
    ).strftime(_ISO)


def next_interval(current: str, *, kept: bool) -> str:
    """档位步进（纯函数）：kept=后移一位（末档 30d 封顶循环）；decayed=回前一档（最少 '5m'）。"""
    labels = C.FORGET_BASELINE_LABELS
    idx = labels.index(current)
    return labels[min(idx + 1, len(labels) - 1)] if kept else labels[max(idx - 1, 0)]


def interval_seconds(interval: str) -> int:
    """档位 → 基线秒数（flows §8 序列，常量段逐位对齐）。"""
    return _INTERVAL_SECONDS[interval]


async def schedule_first_review(payload: dict[str, Any]) -> None:
    """判过 mastered → 首档复习任务（幂等：已有 pending 任务 no-op）。"""
    lp_id = int(payload["lp_id"])
    existing = await db.q_one(
        "SELECT id FROM review_task WHERE user_id = :user_id AND lp_id = :lp_id "
        "AND status = 'pending' AND deleted_at IS NULL",
        {"lp_id": lp_id},
    )
    if existing is not None:
        return
    # RETURNING 必走 q_one（fetchall 消费完避免 statement in progress 卡住调用方 tx commit）。
    await db.q_one(
        _INSERT,
        {
            "lp_id": lp_id,
            "due_at": _due_at(interval_seconds("5m"), 1.0),
            "iv": "5m",
            "adj": 1.0,
            "now": _utc_now(),
        },
    )


async def on_review_complete(
    lp: dict[str, Any], result: str, ai_adjust: float
) -> dict[str, Any]:
    """复习完成 → 下一档任务（kept 后移/decayed 回退）+ kept 边迁移；返回新任务行。

    kept 边迁移幂等守卫（检验式复习 · 2026-12-04）：lp 已「已掌握」（复检通过）
    → 跳过迁移（不重复走需复习→已掌握边，规避 #29）但继续建下档任务。
    """
    lp_id = int(lp["lp_id"])
    if result == "kept":
        cur_status = await db.q_one(
            "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id "
            "AND deleted_at IS NULL",
            {"lp": lp_id},
        )
        if cur_status is not None and cur_status["status"] != "已掌握":
            await update_lp_status(lp_id, "已掌握")  # flows §2 kept 边，同事务
    iv = next_interval(str(lp["baseline_interval"]), kept=(result == "kept"))
    row = await db.q_one(
        _INSERT,
        {
            "lp_id": lp_id,
            "due_at": _due_at(interval_seconds(iv), ai_adjust),
            "iv": iv,
            "adj": float(ai_adjust),
            "now": _utc_now(),
        },
    )
    return {"review_task_id": int(row["id"]), "due_at": row["due_at"], "baseline_interval": row["baseline_interval"]}


# 模块导入期注册（hooks registry 每进程一次；测试可用 _CHECK_MASTERED_HOOKS 清场）。
hooks.register_check_mastered(schedule_first_review)
