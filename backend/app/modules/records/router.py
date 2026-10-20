"""records 路由（T-061/T-065，契约 §7）：GET /records 周期聚合 + GET /records/range 趋势。

- query period/value 与 range period/from/to 均经 service 校验
  （单期非法 → 400 #31 RECORD_PERIOD_INVALID；range 非法/from>to/跨度 >92 → 422 #1）。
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


@router.get("/records/range")
async def get_records_range(
    period: str = Query(...),
    from_: str = Query(..., alias="from"),
    to: str = Query(...),
) -> dict[str, Any]:
    return await service.get_range(period, from_, to)
