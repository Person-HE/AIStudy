"""monitoring 路由（T-082/T-083，契约 §9 /monitoring/*）：失焦决策 + 参数只读下发。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.config import constants as C
from app.core import db
from app.modules.agent import service as agent_service  # S5-B：B 轨读值（一.14 走 service）
from app.modules.monitoring import service
from app.modules.monitoring.schema import FocusIn

router = APIRouter(tags=["monitoring"])


@router.post("/monitoring/focus")
async def focus(body: FocusIn) -> dict[str, Any]:
    """失焦分级决策（决策点⑧）：无学习数据读写；护栏先行，AI 仅强介入分支。"""
    return await service.evaluate_focus(body)


@router.get("/monitoring/status")
async def status() -> dict[str, Any]:
    """T-083 参数只读下发（契约 §9）：B 轨键=运行期读值（回落常量表默认，S5-B）。

    - thresholds/hint_cooldown_ms 逐值经 agent.policy（policy_rule 有登记用之，
      否则 constants 默认——与 /monitoring/focus 消费面同源，下发/决策一致面）；
      无 env/settings 旁路（check_param_freeze 判定面 1~6 持续成立）；PUT/POST
      路由不存在——契约无写方法，尝试 PUT→405。adjustable=false 语义=无设置 UI
      （B 轨调节仅经 agent 自动档循环，一.19）。
    - last_event_at=behavior_event 本用户最大 ts（最近上报时间；无事件→null）。
    - 前端 App 启动取一次存 pinia（T-085/T-083），不轮询、无设置 UI。
    """
    row = await db.q_one(
        "SELECT MAX(ts) AS last_ts FROM behavior_event WHERE user_id = :user_id",
        {},
    )
    return {
        "last_event_at": row["last_ts"] if row is not None else None,
        "thresholds": {
            "idle_ms": await agent_service.read_policy_int("IDLE_MS", C.IDLE_MS),
            "strong_ms": await agent_service.read_policy_int("STRONG_MS", C.STRONG_MS),
        },
        "hint_cooldown_ms": await agent_service.read_policy_int(
            "HINT_COOLDOWN_MS", C.HINT_COOLDOWN_MS
        ),
        "adjustable": False,
    }
