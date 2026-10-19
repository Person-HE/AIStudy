"""kbs 域 schema（T-031/T-032；契约 §4 体形逐字）。

POST /kbs 仅 name/description 两字段（无 goal_id——B14 类口径，目标库归 T-023）；
DELETE 体 {confirm:true}（缺失→按 False 走 #39，路由层 Optional body 保 204 形态）；
POST docs 三源：multipart file（PDF）/ {type:"note",content} / {type:"link",url}
（type 非法→#15 #14 由路由/service 判定，此处仅字面 schema）。
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class KbCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    description: Optional[str] = Field(default=None, min_length=1, max_length=200)


class KbDeleteIn(BaseModel):
    confirm: bool = False


class NoteDocIn(BaseModel):
    type: Literal["note"]
    content: str = Field(min_length=1)


class LinkDocIn(BaseModel):
    type: Literal["link"]
    url: str = Field(min_length=1)


class ExpandIn(BaseModel):
    """POST /kbs/{kb_id}/expand 体（契约 §4：scope="kb" 固定、focus 可选）。"""

    scope: Literal["kb"]
    focus: Optional[str] = Field(default=None, min_length=1, max_length=200)


class DocCreateOut(BaseModel):
    doc_id: int
    job_id: int


class DocItem(BaseModel):
    doc_id: int
    type: Literal["pdf", "note", "link", "ai_generated"]
    title: str
    status: Literal["parsing", "ready", "failed"]
    error_code: Optional[str] = None


class DocsOut(BaseModel):
    items: list[DocItem]


class PointItem(BaseModel):
    """GET /kbs/{kb_id}/points 列表项（契约 §4：lp_count 纵向计数）。"""

    kp_id: int
    title: str
    summary: str
    order_index: int
    lp_count: int


class PointsOut(BaseModel):
    items: list[PointItem]


class LpBrief(BaseModel):
    """kp 详情内小点摘要（契约 §4 status/mastery 直读）。"""

    lp_id: int
    title: str
    est_minutes: int
    status: str
    mastery: float


class KpDetailOut(BaseModel):
    kp_id: int
    title: str
    summary: str
    points: list[LpBrief]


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


class ExpandOut(BaseModel):
    job_id: int


class KbsOut(BaseModel):
    items: list[KbItem]


__all__ = [
    "DocCreateOut",
    "DocItem",
    "DocsOut",
    "ExpandIn",
    "KbCreateIn",
    "KbCreateOut",
    "KbDeleteIn",
    "KbItem",
    "KbsOut",
    "KpDetailOut",
    "LpBrief",
    "LinkDocIn",
    "NoteDocIn",
    "PointItem",
    "PointsOut",
]
