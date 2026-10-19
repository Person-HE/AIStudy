"""kbs 域 schema（T-031；契约 §4 体形逐字）。

POST /kbs 仅 name/description 两字段（无 goal_id——B14 类口径，目标库归 T-023）；
DELETE 体 {confirm:true}（缺失→按 False 走 #39，路由层 Optional body 保 204 形态）。
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class KbCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    description: Optional[str] = Field(default=None, min_length=1, max_length=200)


class KbDeleteIn(BaseModel):
    confirm: bool = False


class KbCreateOut(BaseModel):
    kb_id: int
    name: str
    created_at: str


class KbItem(BaseModel):
    kb_id: int
    name: str
    description: Optional[str] = None
    doc_count: int
    point_count: int


class KbsOut(BaseModel):
    items: list[KbItem]


__all__ = [
    "KbCreateIn",
    "KbCreateOut",
    "KbDeleteIn",
    "KbItem",
    "KbsOut",
]
