"""monitoring 路由（T-082/T-083，契约 §9 /monitoring/*）：失焦决策 + 参数只读。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.modules.monitoring import service
from app.modules.monitoring.schema import FocusIn

router = APIRouter(tags=["monitoring"])


@router.post("/monitoring/focus")
async def focus(body: FocusIn) -> dict[str, Any]:
    """失焦分级决策（决策点⑧）：无学习数据读写；护栏先行，AI 仅强介入分支。"""
    return await service.evaluate_focus(body)
