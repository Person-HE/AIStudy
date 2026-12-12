"""agent schema（S2 影子模式核对面）：GET /agent/proposals 响应模型（字段级 pydantic，一.13）。"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class ProposalItem(BaseModel):
    """adaptation_log 行投影（影子提案/执行台账统一读形，executed 恒 0 直至放权）。"""

    id: int
    autonomy_level: str
    key_name: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    reason: str
    trigger_state: Optional[str] = None
    executed: bool
    created_at: str


class ProposalsOut(BaseModel):
    """GET /agent/proposals?limit：最近提案列表（id 降序）。"""

    items: list[ProposalItem]
    total: int = Field(ge=0)


class ConfirmIn(BaseModel):
    """POST /agent/proposals/{id}/confirm 请求体：确认闸显式布尔（T-102 先例）。"""

    confirm_ok: bool = False


class ConfirmOut(BaseModel):
    """确认执行结果：executed=执行/已执行；idempotent=重复确认幂等面。"""

    id: int
    executed: bool
    idempotent: bool = False


class ToolDefOut(BaseModel):
    """工具注册表项（一.19 三档标注面）。"""

    key: str
    label: str
    autonomy: Literal["auto", "confirm", "forbidden"]
    note: str = ""


class ToolsOut(BaseModel):
    """GET /agent/tools：工具注册表（只读核对）。"""

    tools: list[ToolDefOut]
