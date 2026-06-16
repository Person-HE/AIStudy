"""自适应调整 API"""
import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.schemas.companion import (
    AdaptiveFeedbackRequest,
    AdaptiveFeedbackResponse,
    AdaptiveEventAcceptRequest,
)

router = APIRouter(prefix="/adaptive", tags=["adaptive"])


@router.post("/feedback", response_model=AdaptiveFeedbackResponse)
async def adaptive_feedback(
    body: AdaptiveFeedbackRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取自适应调整建议"""
    from app.services.adaptive_service import AdaptiveController
    actions = await AdaptiveController.evaluate(db, user.id, body.context)
    return AdaptiveFeedbackResponse(
        actions=actions,
        hasAdjustment=len(actions) > 0,
    )


@router.post("/events/{event_id}/accept")
async def accept_adaptive_event(
    event_id: str,
    body: AdaptiveEventAcceptRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """接受/拒绝调整建议"""
    from app.services.adaptive_service import AdaptiveController
    event = await AdaptiveController.record_outcome(
        db, uuid.UUID(event_id), body.accepted, body.outcomeScore,
    )
    return {"success": event is not None}
