"""events 路由（T-081，契约 §9）：POST /events/batch 行为批量上报 + 介入回执。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.modules.events import service
from app.modules.events.schema import BatchIn, BatchOut

router = APIRouter(tags=["events"])


@router.post("/events/batch", status_code=202, response_model=BatchOut)
async def submit_batch(body: BatchIn) -> dict[str, Any]:
    return await service.submit_batch(body)
