"""接口层（T-073 v2 检验式）：契约 §8 /reviews 前端消费面。

- 复习完成不再有自述端点（2026-12-04 改造）：检验判定经 core.hooks.check_complete
  → review.complete.settle_from_check 自动结转；前端「去检验」跳检域发起检验。
- GET /reviews/{id} 任务详情读口（承接 #32 抛出点；回访台行内校验用）。
"""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter

from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core import db
from app.modules.review import service as review_service

router = APIRouter(tags=["review"])


@router.get("/reviews")
async def list_reviews(due: Literal["today", "overdue", "all"] = "today"):
    """rule 1：query 按 due 语义过滤；默认 today（B17：无 status/done 语义）。"""
    return await review_service.list_tasks(due)


@router.get("/reviews/upcoming")
async def upcoming_reviews():
    """rule 2：未来 7 天 {items:[...]}（B17：items 键非裸数组）。"""
    return await review_service.upcoming()


@router.get("/reviews/{review_task_id}")
async def get_review_task(review_task_id: int) -> dict[str, Any]:
    """任务详情（id/lp_id/due_at/status/result）；不存在 → 404 #32。

    注册顺序在 /reviews 与 /reviews/upcoming 之后（静态段优先于 {id} 匹配）。
    """
    row = await db.q_one(
        "SELECT id, lp_id, due_at, status, result FROM review_task "
        "WHERE id = :rid AND user_id = :user_id AND deleted_at IS NULL",
        {"rid": review_task_id},
    )
    if row is None:
        raise AppError(ErrorCode.REVIEW_TASK_NOT_FOUND, details={"review_task_id": review_task_id})
    return dict(row)
