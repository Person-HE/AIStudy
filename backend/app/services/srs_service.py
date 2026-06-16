"""SM-2 间隔重复调度服务"""
import math
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.study import ReviewSchedule
from app.models.kb import KBNode


def score_to_quality(assessment_score: float, mode: str = "quiz", response_time: float = 0) -> int:
    """将评估分数映射为 SM-2 quality 等级 (0-5)"""
    if mode == "quiz":
        if assessment_score >= 95:
            return 5
        elif assessment_score >= 80:
            return 4
        elif assessment_score >= 60:
            return 3
        elif assessment_score >= 40:
            return 2
        elif assessment_score >= 20:
            return 1
        return 0
    elif mode == "feynman":
        if assessment_score >= 90:
            return 5
        elif assessment_score >= 70:
            return 4
        elif assessment_score >= 50:
            return 3
        return 1
    elif mode == "interview":
        if assessment_score >= 85 and response_time < 30:
            return 5
        elif assessment_score >= 70:
            return 4
        elif assessment_score >= 55:
            return 3
        return 1
    # 默认按 quiz 处理
    if assessment_score >= 80:
        return 4
    elif assessment_score >= 60:
        return 3
    return 1


def calculate_next_review(schedule: ReviewSchedule, quality: int) -> ReviewSchedule:
    """SM-2 核心算法：根据复习质量计算下次复习时间"""
    if quality >= 3:
        # 成功回忆
        if schedule.repetition == 0:
            schedule.interval = 1
        elif schedule.repetition == 1:
            schedule.interval = 6
        else:
            schedule.interval = round(schedule.interval * schedule.ease_factor)
        schedule.repetition += 1
    else:
        # 遗忘：重置
        schedule.repetition = 0
        schedule.interval = 1
        schedule.ease_factor = max(1.3, schedule.ease_factor - 0.2)

    # 更新难度因子
    schedule.ease_factor = max(
        1.3,
        schedule.ease_factor + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)),
    )

    schedule.next_review = datetime.utcnow() + timedelta(days=schedule.interval)
    schedule.last_quality = quality
    schedule.total_reviews += 1
    schedule.last_reviewed = datetime.utcnow()

    # 更新状态
    if schedule.repetition == 0:
        schedule.status = "lapsed"
    elif schedule.repetition >= 5 and schedule.interval >= 21:
        schedule.status = "matured"
    else:
        schedule.status = "learning"

    return schedule


def estimate_retention(schedule: ReviewSchedule) -> float:
    """基于艾宾浩斯遗忘曲线估算当前记忆保持率 R = e^(-t/S)"""
    if schedule.last_reviewed is None or schedule.interval == 0:
        return 0.0
    elapsed_hours = (datetime.utcnow() - schedule.last_reviewed).total_seconds() / 3600
    stability = schedule.interval * 24  # 天转小时
    retention = math.exp(-elapsed_hours / stability)
    return max(0.0, min(1.0, retention))


class SRSService:
    """间隔重复调度服务"""

    @staticmethod
    async def get_or_create(db: AsyncSession, user_id: uuid.UUID, node_id: uuid.UUID) -> ReviewSchedule:
        """获取或创建复习调度记录"""
        result = await db.execute(
            select(ReviewSchedule).where(
                ReviewSchedule.user_id == user_id,
                ReviewSchedule.node_id == node_id,
            )
        )
        schedule = result.scalar_one_or_none()
        if schedule is None:
            schedule = ReviewSchedule(
                user_id=user_id,
                node_id=node_id,
                repetition=0,
                ease_factor=2.5,
                interval=0,
                next_review=datetime.utcnow(),
                mastery_level=0.0,
                last_quality=0,
                total_reviews=0,
                retention_rate=0.0,
                status="new",
            )
            db.add(schedule)
            await db.flush()
        return schedule

    @staticmethod
    async def submit_review(
        db: AsyncSession,
        user_id: uuid.UUID,
        node_id: uuid.UUID,
        quality: int,
    ) -> ReviewSchedule:
        """提交复习结果，更新 SM-2 参数"""
        schedule = await SRSService.get_or_create(db, user_id, node_id)
        schedule = calculate_next_review(schedule, quality)
        schedule.retention_rate = estimate_retention(schedule)
        await db.commit()
        await db.refresh(schedule)
        return schedule

    @staticmethod
    async def submit_assessment_review(
        db: AsyncSession,
        user_id: uuid.UUID,
        node_id: uuid.UUID,
        assessment_score: float,
        mode: str = "quiz",
        response_time: float = 0,
    ) -> ReviewSchedule:
        """通过评估分数提交复习结果"""
        quality = score_to_quality(assessment_score, mode, response_time)
        return await SRSService.submit_review(db, user_id, node_id, quality)

    @staticmethod
    async def get_due_reviews(
        db: AsyncSession,
        user_id: uuid.UUID,
        kb_id: uuid.UUID | None = None,
    ) -> list[ReviewSchedule]:
        """获取当前到期需要复习的节点"""
        now = datetime.utcnow()
        query = select(ReviewSchedule).where(
            ReviewSchedule.user_id == user_id,
            ReviewSchedule.next_review <= now,
            ReviewSchedule.status.in_(["learning", "matured", "lapsed"]),
        )
        if kb_id:
            query = query.join(KBNode, ReviewSchedule.node_id == KBNode.id).where(
                KBNode.kb_id == kb_id
            )
        query = query.order_by(ReviewSchedule.retention_rate.asc())
        result = await db.execute(query)
        return list(result.scalars().all())

    @staticmethod
    async def get_all_schedules(
        db: AsyncSession,
        user_id: uuid.UUID,
        kb_id: uuid.UUID | None = None,
    ) -> list[ReviewSchedule]:
        """获取用户所有复习调度"""
        query = select(ReviewSchedule).where(ReviewSchedule.user_id == user_id)
        if kb_id:
            query = query.join(KBNode, ReviewSchedule.node_id == KBNode.id).where(
                KBNode.kb_id == kb_id
            )
        result = await db.execute(query)
        return list(result.scalars().all())

    @staticmethod
    async def get_retention(db: AsyncSession, user_id: uuid.UUID, node_id: uuid.UUID) -> float:
        """获取某节点当前记忆保持率"""
        result = await db.execute(
            select(ReviewSchedule).where(
                ReviewSchedule.user_id == user_id,
                ReviewSchedule.node_id == node_id,
            )
        )
        schedule = result.scalar_one_or_none()
        if schedule is None:
            return 0.0
        return estimate_retention(schedule)

    @staticmethod
    async def get_forecast(db: AsyncSession, user_id: uuid.UUID, days: int = 7) -> list[dict]:
        """获取未来 N 天的复习量预测"""
        schedules = await SRSService.get_all_schedules(db, user_id)
        forecast = []
        for i in range(days):
            target_date = datetime.utcnow() + timedelta(days=i)
            count = sum(
                1 for s in schedules
                if s.next_review and s.next_review.date() <= target_date.date()
                and s.status in ("learning", "matured", "lapsed")
            )
            forecast.append({
                "date": target_date.date().isoformat(),
                "reviewCount": count,
            })
        return forecast

    @staticmethod
    async def update_mastery_from_assessment(
        db: AsyncSession,
        user_id: uuid.UUID,
        node_id: uuid.UUID,
        score: float,
        mode: str = "quiz",
    ) -> ReviewSchedule:
        """评估后更新掌握度和复习计划"""
        schedule = await SRSService.get_or_create(db, user_id, node_id)

        # 更新掌握度 (加权移动平均)
        weight = 0.4 if mode == "interview" else 0.3 if mode == "feynman" else 0.2
        schedule.mastery_level = schedule.mastery_level * (1 - weight) + (score / 100) * weight

        # 更新复习调度
        quality = score_to_quality(score, mode)
        schedule = calculate_next_review(schedule, quality)
        schedule.retention_rate = estimate_retention(schedule)

        await db.commit()
        await db.refresh(schedule)
        return schedule
