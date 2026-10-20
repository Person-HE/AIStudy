"""achievement 路由（T-062，契约 §7）：GET /achievement 养成状态。

exp 写入只走服务内部钩子（无对外 POST 端点）；施工期口径见 service 模块注。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.modules.achievement import service

router = APIRouter(tags=["achievement"])


@router.get("/achievement")
async def get_achievement() -> dict[str, Any]:
    return await service.get_achievement()
