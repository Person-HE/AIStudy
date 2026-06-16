import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_password_hash, verify_password
from app.models.user import User, UserProfile
from app.schemas.user import UserProfileUpdate, UserRegister


class UserService:
    @staticmethod
    async def create_user(db: AsyncSession, user_data: UserRegister) -> User:
        hashed_password = get_password_hash(user_data.password)
        user = User(
            username=user_data.username,
            email=user_data.email,
            hashed_password=hashed_password,
        )
        db.add(user)
        await db.flush()
        profile = UserProfile(user_id=user.id)
        db.add(profile)
        await db.commit()
        await db.refresh(user)
        return user

    @staticmethod
    async def authenticate_user(db: AsyncSession, username: str, password: str) -> User | None:
        result = await db.execute(select(User).where(User.username == username))
        user = result.scalar_one_or_none()
        if user is None:
            return None
        if not verify_password(password, user.hashed_password):
            return None
        return user

    @staticmethod
    async def get_user_by_id(db: AsyncSession, user_id: uuid.UUID) -> User | None:
        result = await db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_user_by_username(db: AsyncSession, username: str) -> User | None:
        result = await db.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_user_profile(db: AsyncSession, user_id: uuid.UUID) -> UserProfile | None:
        result = await db.execute(select(UserProfile).where(UserProfile.user_id == user_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def update_user_profile(db: AsyncSession, user_id: uuid.UUID, profile_data: UserProfileUpdate) -> UserProfile:
        result = await db.execute(select(UserProfile).where(UserProfile.user_id == user_id))
        profile = result.scalar_one_or_none()
        if profile is None:
            profile = UserProfile(user_id=user_id)
            db.add(profile)
            await db.flush()
        update_data = profile_data.model_dump(exclude_unset=True)
        if "name" in update_data:
            del update_data["name"]
        if "email" in update_data:
            user_result = await db.execute(select(User).where(User.id == user_id))
            user = user_result.scalar_one_or_none()
            if user is not None:
                user.email = update_data.pop("email")
        if "avatar" in update_data:
            user_result = await db.execute(select(User).where(User.id == user_id))
            user = user_result.scalar_one_or_none()
            if user is not None:
                user.avatar = update_data.pop("avatar")
        if "learningStatus" in update_data:
            profile.learning_status = update_data.pop("learningStatus")
        if "painPoints" in update_data:
            profile.pain_points = update_data.pop("painPoints")
        if "schedule" in update_data:
            profile.schedule = update_data.pop("schedule")
        if "preferences" in update_data:
            profile.preferences = update_data.pop("preferences")
        await db.commit()
        await db.refresh(profile)
        return profile
