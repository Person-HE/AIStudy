"""学习连续性 API"""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.schemas.companion import StreakResponse

router = APIRouter(prefix="/streak", tags=["streak"])


@router.get("", response_model=StreakResponse)
async def get_streak(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取连续学习数据"""
    from app.services.daily_task_service import StreakService
    streak = await StreakService.get_or_create(db, user.id)
    return StreakResponse(
        currentStreak=streak.current_streak,
        longestStreak=streak.longest_streak,
        totalStudyDays=streak.total_study_days,
        weeklyGoal=streak.weekly_goal,
        weeklyProgress=streak.weekly_progress,
        lastStudyDate=streak.last_study_date.isoformat() if streak.last_study_date else None,
    )
