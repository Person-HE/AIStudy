"""plans 路由（契约 §3 三端点；前缀由 api_router 统一挂 /api/v1）。"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Query

from app.modules.plans import service
from app.modules.plans.schema import (
    ChecklistOut,
    PatchChecklistIn,
    PlansOut,
    TodayOut,
)

router = APIRouter(tags=["plans"])


@router.get("/today", response_model=TodayOut)
async def get_today() -> dict:
    return await service.get_today()


@router.get("/plans", response_model=PlansOut)
async def list_plans(week: Optional[str] = Query(default=None)) -> dict:
    return {"items": await service.list_plans(week)}


@router.patch("/checklist-items/{item_id}", response_model=ChecklistOut)
async def patch_checklist_item(item_id: int, body: PatchChecklistIn) -> dict:
    return await service.patch_checklist_item(item_id, body.done)
