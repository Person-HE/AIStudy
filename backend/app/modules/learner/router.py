"""learner 路由（S1 只读面，契约=智能体中枢 S1 范围）：GET /learner/state|timeline|profile。

- 三端点均 GET；仅 GET /learner/state 与 GET /learner/profile 带显式文档化副作用
  （跃迁追加 state_snapshot / 天级刷新 learner_profile——一.16 口径，同 GET lesson
  两迁先例；副作用规则见 modules/learner/state.py、profile.py 模块 docstring）。
- timeline.minutes ∈ [5,1440]：Query 约束 → 422 #1 由 pydantic 管网承担。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.modules.learner import service
from app.modules.learner.schema import ProfileOut, StateOut, TimelineOut

router = APIRouter(tags=["learner"])


@router.get("/learner/state", response_model=StateOut)
async def get_learner_state() -> dict[str, Any]:
    return await service.get_state()


@router.get("/learner/timeline", response_model=TimelineOut)
async def get_learner_timeline(
    minutes: int = Query(default=60, ge=5, le=1440),
) -> dict[str, Any]:
    return await service.get_timeline(minutes)


@router.get("/learner/profile", response_model=ProfileOut)
async def get_learner_profile() -> dict[str, Any]:
    return await service.get_profile()
