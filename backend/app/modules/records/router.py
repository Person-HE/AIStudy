"""records 路由（T-061，契约 §7）：GET /records 周期聚合。

- query period/value 由 service 校验（非法 → 400 #31 RECORD_PERIOD_INVALID）。
- /records/range 趋势查询归 T-065（本任务不落地，不加戏）。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.modules.records import service

router = APIRouter(tags=["records"])


@router.get("/records")
async def get_records(
    period: str = Query(...),
    value: str = Query(...),
) -> dict[str, Any]:
    return await service.get_record(period, value)
