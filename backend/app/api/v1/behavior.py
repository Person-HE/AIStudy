from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.models.behavior import BehaviorLog
from app.schemas.companion import BehaviorLogRequest
from app.services import gamification_service

router = APIRouter(prefix="/behavior", tags=["behavior"])


@router.post("/log")
async def log_behavior(
    body: BehaviorLogRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        log = BehaviorLog(
            user_id=user.id,
            action_type=body.actionType,
            metadata_=body.metadata,
        )
        db.add(log)
        await db.flush()
        await gamification_service.GamificationService.add_points(db, user.id, body.actionType)
        await db.commit()
        return {"success": True}
    except Exception as e:
        await db.rollback()
        return {"success": False, "error": str(e)}
