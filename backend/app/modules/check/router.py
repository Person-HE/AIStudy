"""check 路由（T-051 开检；T-052 turns；T-053 answers / T-054 complete / T-055 abort+GET 后续挂载）。"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse

from app.modules.check import service, turns
from app.modules.check.schema import CheckStartIn, TurnIn

router = APIRouter(tags=["check"])


@router.post("/points/{lp_id}/checks")
async def start_check(lp_id: int, body: Optional[CheckStartIn] = None) -> Any:
    """开检（B2.10 单 lp 在路径）：新建 201 / running 模式切换 200 同 check_id。"""
    mode = body.mode if body is not None else None
    result = await service.start_check(lp_id, mode)
    created = result.pop("created")
    return JSONResponse(status_code=201 if created else 200, content=result)


@router.post("/checks/{check_id}/turns")
async def check_turn(check_id: int, body: TurnIn) -> StreamingResponse:
    """对话检追问 SSE（T-052）：预检 404#26/409#27/#50/422#1/409#49 先于流建立。"""
    ctx = await turns.turns_preflight(check_id, body.content)
    return StreamingResponse(turns.turn_gen(ctx, body.content), media_type="text/event-stream")
