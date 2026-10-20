"""monitoring 路由（T-082/T-083，契约 §9 /monitoring/*）：失焦决策 + 参数只读。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.config import constants as C
from app.core import db
from app.modules.monitoring import service
from app.modules.monitoring.schema import FocusIn

router = APIRouter(tags=["monitoring"])


@router.post("/monitoring/focus")
async def focus(body: FocusIn) -> dict[str, Any]:
    """失焦分级决策（决策点⑧）：无学习数据读写；护栏先行，AI 仅强介入分支。"""
    return await service.evaluate_focus(body)


@router.get("/monitoring/status")
async def status() -> dict[str, Any]:
    """T-083 参数只读下发（契约 §9）：值全读自常量表（R8 冻结、不可调）。

    - thresholds/hint_cooldown_ms/adjustable=常量表逐值（无 env/settings 旁路；
      PUT/POST 路由不存在——契约无写方法，尝试 PUT→405）。
    - last_event_at=behavior_event 本用户最大 ts（最近上报时间；无事件→null）。
      注：常量参数零 DB；last_event_at 为事件流水查询（非 settings 存储）。
    - 前端 App 启动取一次存 pinia（T-085/T-083），不轮询、无设置 UI。
    """
    row = await db.q_one(
        "SELECT MAX(ts) AS last_ts FROM behavior_event WHERE user_id = :user_id",
        {},
    )
    return {
        "last_event_at": row["last_ts"] if row is not None else None,
        "thresholds": {"idle_ms": C.IDLE_MS, "strong_ms": C.STRONG_MS},
        "hint_cooldown_ms": C.HINT_COOLDOWN_MS,
        "adjustable": False,
    }
