"""SRS 间隔重复 API"""
import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.schemas.companion import (
    DueReviewsResponse,
    ReviewSubmitRequest,
    ReviewSubmitResponse,
    ForecastResponse,
)

router = APIRouter(prefix="/srs", tags=["srs"])


@router.get("/due-reviews", response_model=DueReviewsResponse)
async def get_due_reviews(
    kbId: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取到期复习项"""
    from app.services.srs_service import SRSService
    kb_uuid = uuid.UUID(kbId) if kbId else None
    reviews = await SRSService.get_due_reviews(db, user.id, kb_uuid)
    review_dicts = []
    for r in reviews:
        review_dicts.append({
            "nodeId": str(r.node_id),
            "nextReview": r.next_review.isoformat() if r.next_review else None,
            "retentionRate": r.retention_rate,
            "repetition": r.repetition,
            "interval": r.interval,
            "status": r.status,
        })
    return DueReviewsResponse(reviews=review_dicts, totalCount=len(review_dicts))


@router.post("/submit-review", response_model=ReviewSubmitResponse)
async def submit_review(
    body: ReviewSubmitRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """提交复习结果"""
    from app.services.srs_service import SRSService
    if body.assessmentScore is not None:
        schedule = await SRSService.submit_assessment_review(
            db, user.id, uuid.UUID(body.nodeId),
            body.assessmentScore, body.assessmentMode,
        )
    else:
        schedule = await SRSService.submit_review(
            db, user.id, uuid.UUID(body.nodeId), body.quality,
        )
    return ReviewSubmitResponse(
        nextReviewDate=schedule.next_review.isoformat() if schedule.next_review else "",
        interval=schedule.interval,
        easeFactor=schedule.ease_factor,
        masteryLevel=schedule.mastery_level,
        retentionRate=schedule.retention_rate,
        status=schedule.status,
    )


@router.get("/forecast", response_model=ForecastResponse)
async def get_forecast(
    days: int = 7,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取复习预测"""
    from app.services.srs_service import SRSService
    forecast = await SRSService.get_forecast(db, user.id, days)
    return ForecastResponse(forecast=forecast)
