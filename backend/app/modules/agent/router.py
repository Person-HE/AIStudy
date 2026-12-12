"""agent 路由（核对面）：GET proposals/tools + POST /agent/proposals/{id}/confirm 确认链。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.modules.agent import service
from app.modules.agent.schema import ConfirmIn, ConfirmOut, ProposalsOut, ToolsOut

router = APIRouter(tags=["agent"])


@router.get("/agent/proposals", response_model=ProposalsOut)
async def get_agent_proposals(
    limit: int = Query(default=20, ge=1, le=50),
) -> dict[str, Any]:
    return await service.list_proposals(limit)


@router.get("/agent/tools", response_model=ToolsOut)
async def get_agent_tools() -> dict[str, Any]:
    return {"tools": service.list_tool_defs()}


@router.post("/agent/proposals/{proposal_id}/confirm", response_model=ConfirmOut)
async def confirm_agent_proposal(proposal_id: int, body: ConfirmIn) -> dict[str, Any]:
    """确认档执行链：confirm_ok 闸 + 幂等 + autonomy 校验（规则见 service）。"""
    return await service.confirm_proposal(proposal_id, body.confirm_ok)
