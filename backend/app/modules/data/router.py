"""T-102/T-103/T-107 数据管理路由（契约 §11）：GET /data/export + POST /data/clear-events
+ POST /data/restore + DELETE /data/records（无 GET /data/deleted——B19 契约外）。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response
from fastapi.responses import StreamingResponse

from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.data import clear, delete_records, restore, service

router = APIRouter()


@router.get("/data/export")
async def export_data() -> StreamingResponse:
    return await service.export_response()


@router.post("/data/clear-events")
async def clear_events(body: dict[str, Any]) -> dict[str, int]:
    if not clear.confirm_ok(body):
        raise AppError(ErrorCode.CONFIRM_REQUIRED)
    return await clear.clear_events()


@router.post("/data/restore")
async def restore_row(body: dict[str, Any]) -> Response:
    await restore.restore_row(body)
    return Response(status_code=204)


@router.delete("/data/records")
async def delete_records_row(body: dict[str, Any]) -> dict[str, Any]:
    if not clear.confirm_ok(body):
        raise AppError(ErrorCode.CONFIRM_REQUIRED)
    return await delete_records.delete_records(body)
