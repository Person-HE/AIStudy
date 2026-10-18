"""LearningPoint 状态机白名单（T-004 规则 4）。

权威：domain-model §4 迁移矩阵的 **9 条合法边**（第 2 轮 B5 修正：含检中→待检 abort 边）
+ decayed 保持自环（需复习→需复习，契约 §8/flows §8）。其余迁移一律非法，
抛 INVALID_STATE_TRANSITION（error-handling #29）。

枚举字面量按设计原文使用中文（任务件 update_lp_status(lp,'已掌握') 与 §4 矩阵逐字一致）。
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.core.db import q_one, execute
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

# domain-model §4：6 态
LP_STATES = ("未学", "学习中", "待检", "检中", "已掌握", "需复习")

# 9 条合法边（矩阵 ✅ 格逐条落位）+ 1 条 decayed 保持自环
LP_EDGES: frozenset[tuple[str, str]] = frozenset(
    {
        ("未学", "学习中"),        # ① 开始学习（GET lesson 首访，红线一.16）
        ("学习中", "待检"),        # ② 学完标记（points/complete）
        ("待检", "检中"),          # ③ 进入检
        ("检中", "未学"),          # ④ 判未掌握回流（AC-009-2）
        ("检中", "待检"),          # ⑤ 中止回待检（abort，AC-010-2，B5 补边）
        ("检中", "已掌握"),        # ⑥ 判定掌握
        ("已掌握", "需复习"),      # ⑦ 遗忘曲线到期
        ("需复习", "学习中"),      # ⑧ 复习进入重学
        ("需复习", "已掌握"),      # ⑨ 复习通过（kept，契约 §8）
        ("需复习", "需复习"),      # 自环：decayed 保持（不迁移但合法）
    }
)


async def update_lp_status(lp_id: int, to_status: str) -> str:
    """按白名单迁移学习点状态。返回迁移前的状态。

    - 小点不存在（含软删）→ LP_NOT_FOUND #30
    - 非白名单迁移 → INVALID_STATE_TRANSITION #29
    - 目标态==当前态且非 decayed 自环 → 同样按非法迁移处理（幂等由各调用方契约条款负责）
    """
    if to_status not in LP_STATES:
        raise AppError(
            ErrorCode.INVALID_STATE_TRANSITION,
            details={"lp_id": lp_id, "to": to_status, "reason": "目标状态不在六态枚举"},
        )
    row = await q_one(
        "SELECT status FROM learning_point WHERE id = :lp_id AND user_id = :user_id AND deleted_at IS NULL",
        {"lp_id": lp_id},
    )
    if row is None:
        raise AppError(ErrorCode.LP_NOT_FOUND, details={"lp_id": lp_id})
    from_status = row["status"]
    if (from_status, to_status) not in LP_EDGES:
        raise AppError(
            ErrorCode.INVALID_STATE_TRANSITION,
            details={"lp_id": lp_id, "from": from_status, "to": to_status},
        )
    if from_status == to_status:  # decayed 自环：不落写
        return from_status
    await execute(
        "UPDATE learning_point SET status = :to_status, updated_at = :now "
        "WHERE id = :lp_id AND user_id = :user_id",
        {"lp_id": lp_id, "to_status": to_status, "now": _utc_now()},
    )
    return from_status


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
