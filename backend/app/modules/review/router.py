"""接口层（T-073/T-074）：契约 §8 /reviews 前端消费面。

路由形态同 records/users：APIRouter 无 prefix，路径显式 /reviews/...。
"""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.modules.review import complete as review_complete
from app.modules.review import service as review_service

router = APIRouter(tags=["review"])


class ReviewCompleteBody(BaseModel):
    """rule 1 体形：self_report 可选文本 0..500（422 #1 走 RequestValidationError 统一管网）。"""

    self_report: Optional[str] = Field(default=None, max_length=500)


@router.post("/reviews/{review_task_id}/complete")
async def complete_review(review_task_id: int, body: Optional[ReviewCompleteBody] = None):
    return await review_complete.complete_review(
        review_task_id, body.self_report if body is not None else None
    )


@router.get("/reviews")
async def list_reviews(due: Literal["today", "overdue", "all"] = "today"):
    """rule 1：query 按 due 语义过滤；默认 today（B17：无 status/done 语义）。"""
    return await review_service.list_tasks(due)


@router.get("/reviews/upcoming")
async def upcoming_reviews():
    """rule 2：未来 7 天 {items:[...]}（B17：items 键非裸数组）。"""
    return await review_service.upcoming()
