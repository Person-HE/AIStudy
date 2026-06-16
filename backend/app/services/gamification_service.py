import math
import random
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.behavior import GamificationState
from app.models.user import User


POINT_VALUES = {
    "complete_goal": 50,
    "correct_answer": 20,
    "save_note": 10,
    "view_node": 5,
    "finish_rest": 15,
    "win_game": 30,
    "wrong_answer": -5,
    "idle_long": -10,
    "skip_challenge": -15,
    "rushing_detected": -20,
    "struggle_quiz": -2,
}


class GamificationService:

    @staticmethod
    async def get_gamification_state(db: AsyncSession, user_id: uuid.UUID) -> GamificationState:
        result = await db.execute(
            select(GamificationState).where(GamificationState.user_id == user_id)
        )
        state = result.scalar_one_or_none()
        if state is None:
            state = GamificationState(user_id=user_id, points=0, level=1, combo_count=0, achievements=[])
            db.add(state)
            await db.flush()
        return state

    @staticmethod
    async def add_points(db: AsyncSession, user_id: uuid.UUID, action: str) -> GamificationState:
        state = await GamificationService.get_gamification_state(db, user_id)
        points_delta = POINT_VALUES.get(action, 0)
        bonus = GamificationService.get_random_bonus() if points_delta > 0 else 0
        state.points = state.points + points_delta + bonus
        state.level = GamificationService.calculate_level(state.points)
        await db.flush()
        return state

    @staticmethod
    def calculate_level(points: int) -> int:
        if points <= 0:
            return 1
        return math.floor(math.sqrt(points / 100)) + 1

    @staticmethod
    def get_random_bonus() -> int:
        if random.random() < 0.1:
            return random.randint(10, 60)
        return 0

    @staticmethod
    async def update_combo(db: AsyncSession, user_id: uuid.UUID, increment: bool = True) -> int:
        state = await GamificationService.get_gamification_state(db, user_id)
        if increment:
            state.combo_count = state.combo_count + 1
        else:
            state.combo_count = 0
        await db.flush()
        return state.combo_count

    @staticmethod
    async def get_leaderboard(db: AsyncSession, current_user_id: uuid.UUID, limit: int = 10) -> list[dict]:
        result = await db.execute(
            select(GamificationState.user_id, GamificationState.points, GamificationState.level, User.username)
            .join(User, GamificationState.user_id == User.id)
            .order_by(GamificationState.points.desc())
            .limit(limit)
        )
        rows = result.all()
        leaderboard = []
        for row in rows:
            leaderboard.append({
                "userId": str(row.user_id),
                "username": row.username,
                "points": row.points,
                "level": row.level,
                "isCurrentUser": row.user_id == current_user_id,
            })
        return leaderboard
