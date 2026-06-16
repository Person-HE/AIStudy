from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.user import UserProfileResponse, UserProfileUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/user", tags=["user"])


@router.get("/profile", response_model=UserProfileResponse)
async def get_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = await UserService.get_user_profile(db, current_user.id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found",
        )
    return UserProfileResponse(
        id=str(current_user.id),
        name=current_user.username,
        email=current_user.email,
        avatar=current_user.avatar,
        learningStatus=profile.learning_status if profile.learning_status else {
            "role": "",
            "currentLevel": "",
            "primaryGoal": "",
        },
        painPoints=profile.pain_points if profile.pain_points else [],
        schedule=profile.schedule if profile.schedule else {
            "availableDays": [],
            "dailyHours": 0,
            "preferredTime": "",
        },
        preferences=profile.preferences if profile.preferences else {
            "learningStyle": "",
            "difficultyPreference": "",
        },
    )


@router.patch("/profile", response_model=UserProfileResponse)
async def update_profile(
    profile_data: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = await UserService.update_user_profile(db, current_user.id, profile_data)
    await db.refresh(current_user)
    return UserProfileResponse(
        id=str(current_user.id),
        name=current_user.username,
        email=current_user.email,
        avatar=current_user.avatar,
        learningStatus=profile.learning_status if profile.learning_status else {
            "role": "",
            "currentLevel": "",
            "primaryGoal": "",
        },
        painPoints=profile.pain_points if profile.pain_points else [],
        schedule=profile.schedule if profile.schedule else {
            "availableDays": [],
            "dailyHours": 0,
            "preferredTime": "",
        },
        preferences=profile.preferences if profile.preferences else {
            "learningStyle": "",
            "difficultyPreference": "",
        },
    )
