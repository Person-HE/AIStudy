"""T-102 数据管理路由：GET /data/export + POST /data/clear-events（契约 §11 两端点）。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.data import clear, service

router = APIRouter()


@router.get("/data/export")
async def export_data() -> StreamingResponse:
    return await service.export_response()


@router.post("/data/clear-events")
async def clear_events(body: dict[str, Any]) -> dict[str, int]:
    if not clear.confirm_ok(body):
        raise AppError(ErrorCode.CONFIRM_REQUIRED)
    return await clear.clear_events()
