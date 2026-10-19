"""points 服务（T-026；契约 §5、flows §1、constitution 一.13/一.16、第 2 轮 B3 口径）。

映射表（02-ding-domain.md T-026 业务规则→实现位置）：
- 规则 1 POST /points/{lp_id}/complete body {study_seconds:int?} → complete()：
  当前 status=学习中 → tx 内 update_lp_status(lp_id,'待检')（白名单边②，唯一入口）
  + 学习时长汇总钩子 on_lp_completed(lp_id, minutes)（T-061 填充，本任务空实现占位）。
- 规则 2 status≠学习中一律 409 #29：complete 前置断言（当前态必须=学习中）+
  update_lp_status 白名单兜底。前置断言必要：检中→待检 是 abort 合法边⑤（AC-010-2，
  由检域 abort 端点消费），complete 不能借它放行检中态；同理已掌握→待检 反向迁移不发生（验收 3）；
  无隐式两跳、无 200 幂等（B3 修正，刷新场景由 GET lesson 幂等副作用承接=T-041）。
- 规则 3 study_seconds 缺省=est_minutes×60；minutes=round(study_seconds/60)，
  study_seconds 非负（负值→422 #1）。
- lp 不存在→状态机 #30 LP_NOT_FOUND（404；码表语义=小点不存在，非本任务发明映射）。
"""
from __future__ import annotations

from typing import Any

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.status_machine import update_lp_status


def on_lp_completed(lp_id: int, minutes: int) -> None:
    """学完时长汇总钩子（T-061 填充 learning_record upsert；本任务空实现占位）。"""
    return None


async def complete(lp_id: int, study_seconds: int | None) -> dict[str, Any]:
    async with db.tx():
        row = await db.q_one(
            "SELECT status, est_minutes FROM learning_point "
            "WHERE id = :lp AND user_id = :user_id AND deleted_at IS NULL",
            {"lp": lp_id},
        )
        if row is None:
            raise AppError(ErrorCode.LP_NOT_FOUND, details={"lp_id": lp_id})
        # 规则 2 前置断言：检中→待检 是 abort 合法边⑤，complete 不借道放行非学习中态
        if row["status"] != "学习中":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                details={"lp_id": lp_id, "from": row["status"], "to": "待检"},
            )
        seconds = study_seconds if study_seconds is not None else row["est_minutes"] * 60  # 规则 3 缺省
        await update_lp_status(lp_id, "待检")  # 规则 1：白名单边②，唯一入口
        on_lp_completed(lp_id, round(seconds / 60))
    return {"lp_id": lp_id, "status": "待检"}


__all__ = ["complete", "on_lp_completed"]
