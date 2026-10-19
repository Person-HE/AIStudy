"""goals 路由（契约 §3 四端点；前缀由 api_router 统一挂 /api/v1；无 DELETE——规则 5）。"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter

from app.modules.goals import service
from app.modules.goals.schema import (
    GoalCreateIn,
    GoalCreateOut,
    GoalDetail,
    GoalsOut,
    RefineIn,
    RefineOut,
)

router = APIRouter(tags=["goals"])


@router.post("/goals", status_code=201, response_model=GoalCreateOut)
async def create_goal(body: GoalCreateIn) -> dict:
    return await service.create_goal(body.description, body.source_text, body.diagnostic_id)


@router.get("/goals", response_model=GoalsOut, response_model_exclude_none=True)
async def list_goals(status: Literal["active", "done", "archived", "all"] = "active") -> dict:
    return {"items": await service.list_goals(status)}


@router.get("/goals/{goal_id}", response_model=GoalDetail, response_model_exclude_none=True)
async def get_goal(goal_id: int) -> dict:
    return await service.get_goal(goal_id)


@router.post("/goals/{goal_id}/refine", status_code=202, response_model=RefineOut)
async def refine_goal(goal_id: int, body: RefineIn) -> dict:
    return await service.refine(goal_id)
