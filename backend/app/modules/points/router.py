"""points 路由（T-026 只做 complete；points 查询在 T-034；前缀由 api_router 统一挂 /api/v1）。"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter

from app.modules.points import service
from app.modules.points.schema import CompleteIn, CompleteOut

router = APIRouter(tags=["points"])


@router.post("/points/{lp_id}/complete", response_model=CompleteOut)
async def complete_point(lp_id: int, body: Optional[CompleteIn] = None) -> dict:
    seconds = body.study_seconds if body is not None else None
    return await service.complete(lp_id, seconds)
