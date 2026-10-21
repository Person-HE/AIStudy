"""T-101 数据导出路由：GET /data/export（契约 §11 唯一此路径；B19 无 /data/deleted）。"""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.modules.data import service

router = APIRouter()


@router.get("/data/export")
async def export_data() -> StreamingResponse:
    return await service.export_response()
