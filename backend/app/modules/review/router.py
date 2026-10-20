"""接口层（T-073/T-074）：契约 §8 /reviews 前端消费面。

路由形态同 records/users：APIRouter 无 prefix，路径显式 /reviews/...。
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.modules.review import complete as review_complete

router = APIRouter(tags=["review"])


class ReviewCompleteBody(BaseModel):
    """rule 1 体形：self_report 可选文本 0..500（422 #1 走 RequestValidationError 统一管网）。"""

    self_report: Optional[str] = Field(default=None, max_length=500)


@router.post("/reviews/{review_task_id}/complete")
async def complete_review(review_task_id: int, body: Optional[ReviewCompleteBody] = None):
    return await review_complete.complete_review(
        review_task_id, body.self_report if body is not None else None
    )
