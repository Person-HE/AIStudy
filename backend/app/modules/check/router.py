"""check 路由（T-051；契约 §6——检域其余端点在 T-052~T-055 挂同一 router）。"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.modules.check import service
from app.modules.check.schema import CheckStartIn

router = APIRouter(tags=["check"])


@router.post("/points/{lp_id}/checks")
async def start_check(lp_id: int, body: Optional[CheckStartIn] = None) -> Any:
    """开检（B2.10 单 lp 在路径）：新建 201 / running 模式切换 200 同 check_id。"""
    mode = body.mode if body is not None else None
    result = await service.start_check(lp_id, mode)
    created = result.pop("created")
    return JSONResponse(status_code=201 if created else 200, content=result)
