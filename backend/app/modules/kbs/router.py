"""kbs 路由（T-031；契约 §4 三端点：POST/GET/DELETE /kbs）。"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter

from app.modules.kbs import service
from app.modules.kbs.schema import (
    KbCreateIn,
    KbCreateOut,
    KbDeleteIn,
    KbItem,
    KbsOut,
)

router = APIRouter(tags=["kbs"])


@router.post("/kbs", status_code=201, response_model=KbCreateOut)
async def create_kb(body: KbCreateIn) -> dict:
    return await service.create_kb(body.name, body.description)


@router.get("/kbs", response_model=KbsOut, response_model_exclude_none=True)
async def list_kbs() -> dict:
    return {"items": await service.list_kbs()}


@router.delete("/kbs/{kb_id}", status_code=204)
async def delete_kb(kb_id: int, body: Optional[KbDeleteIn] = None) -> None:
    # body 缺失与 confirm 非 true 同归 #39（危险删除消耗一次显式确认）
    await service.delete_kb(kb_id, bool(body and body.confirm))
