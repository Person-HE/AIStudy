"""实时自适应调整控制器"""
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.study import AdaptiveEvent, DailyTask, ReviewSchedule
from app.services.daily_task_service import DailyTaskService


# 自适应规则定义
RULES = {
    "struggle_detected": {
        "trigger_key": "consecutive_wrong",
        "threshold": 2,
        "actions": [
            {"type": "adjust_difficulty", "delta": -1},
            {"type": "insert_review", "target": "prerequisite_nodes"},
            {"type": "switch_mode", "to": "feynman"},
        ],
        "cooldown_seconds": 300,
    },
    "rush_detected": {
        "trigger_key": "speed_ratio",
        "threshold": 0.3,
        "actions": [
            {"type": "insert_assessment", "mode": "interview", "difficulty": +1},
            {"type": "flag_for_review", "reason": "suspected_shallow_learning"},
        ],
        "cooldown_seconds": 600,
    },
    "idle_detected": {
        "trigger_key": "idle_minutes",
        "threshold": 5,
        "actions": [
            {"type": "offer_simplified_task", "options": ["quick_quiz", "review_flashcard", "take_break"]},
        ],
        "cooldown_seconds": 600,
    },
    "score_drop": {
        "trigger_key": "score_delta",
        "threshold": -20,
        "actions": [
            {"type": "pause_new_learning"},
            {"type": "insert_review", "target": "weak_nodes", "priority": "urgent"},
            {"type": "adjust_plan", "reduce_new_by": 0.5},
        ],
        "cooldown_seconds": 0,
    },
    "mastery_jump": {
        "trigger_key": "consecutive_high_score",
        "threshold": 3,
        "actions": [
            {"type": "adjust_difficulty", "delta": +1},
            {"type": "skip_review", "condition": "retention > 0.9"},
            {"type": "adjust_plan", "increase_new_by": 0.3},
        ],
        "cooldown_seconds": 1800,
    },
    "review_backlog": {
        "trigger_key": "overdue_reviews",
        "threshold": 5,
        "actions": [
            {"type": "adjust_plan", "replace_new_with_review": True},
            {"type": "notify", "message": "你有{count}项待复习，今日优先巩固"},
        ],
        "cooldown_seconds": 3600,
    },
}


class AdaptiveController:
    """实时自适应控制器"""

    @staticmethod
    async def evaluate(
        db: AsyncSession,
        user_id: uuid.UUID,
        context: dict,
    ) -> list[dict]:
        """评估当前上下文，返回需要执行的调整动作"""
        actions = []

        for rule_name, rule in RULES.items():
            if not AdaptiveController._is_triggered(rule, context):
                continue
            if not await AdaptiveController._is_cooled_down(db, user_id, rule_name, rule.get("cooldown_seconds", 300)):
                continue

            for action_def in rule["actions"]:
                actions.append({
                    "rule": rule_name,
                    "action": action_def["type"],
                    "data": action_def,
                    "trigger_data": context,
                })

        return actions

    @staticmethod
    def _is_triggered(rule: dict, context: dict) -> bool:
        """检查规则是否被触发"""
        key = rule["trigger_key"]
        threshold = rule["threshold"]
        value = context.get(key, 0)

        if key == "score_delta":
            return isinstance(value, (int, float)) and value <= threshold
        elif key in ("consecutive_wrong", "idle_minutes", "overdue_reviews", "consecutive_high_score"):
            return isinstance(value, (int, float)) and value >= threshold
        elif key == "speed_ratio":
            return isinstance(value, (int, float)) and value <= threshold
        return False

    @staticmethod
    async def _is_cooled_down(
        db: AsyncSession,
        user_id: uuid.UUID,
        rule_name: str,
        cooldown_seconds: int,
    ) -> bool:
        """检查规则冷却时间"""
        if cooldown_seconds == 0:
            return True
        cutoff = datetime.utcnow() - timedelta(seconds=cooldown_seconds)
        result = await db.execute(
            select(AdaptiveEvent).where(
                AdaptiveEvent.user_id == user_id,
                AdaptiveEvent.trigger_type == rule_name,
                AdaptiveEvent.created_at >= cutoff,
            )
        )
        return result.scalar_one_or_none() is None

    @staticmethod
    async def apply_adjustment(
        db: AsyncSession,
        user_id: uuid.UUID,
        task_id: uuid.UUID | None,
        trigger_type: str,
        action_type: str,
        trigger_data: dict,
        action_data: dict,
    ) -> AdaptiveEvent:
        """记录并应用调整"""
        event = AdaptiveEvent(
            user_id=user_id,
            task_id=task_id,
            trigger_type=trigger_type,
            trigger_data=trigger_data,
            action_type=action_type,
            action_data=action_data,
        )
        db.add(event)

        # 应用调整到当日任务
        if task_id:
            task_result = await db.execute(select(DailyTask).where(DailyTask.id == task_id))
            task = task_result.scalar_one_or_none()
            if task:
                if action_type == "adjust_plan":
                    change = {}
                    if action_data.get("reduce_new_by"):
                        change["remove_node_ids"] = task.node_ids[-1:] if len(task.node_ids) > 1 else []
                    if action_data.get("increase_new_by"):
                        new_result = await db.execute(
                            select(ReviewSchedule).where(
                                ReviewSchedule.user_id == user_id,
                                ReviewSchedule.status.in_(["learning", "lapsed"]),
                            ).limit(1)
                        )
                        extra = new_result.scalar_one_or_none()
                        if extra:
                            change["add_node_ids"] = [str(extra.node_id)]
                    await DailyTaskService.adjust_task(db, task_id, trigger_type, change)

                elif action_type == "insert_review":
                    weak_result = await db.execute(
                        select(ReviewSchedule).where(
                            ReviewSchedule.user_id == user_id,
                            ReviewSchedule.retention_rate < 0.5,
                        ).order_by(ReviewSchedule.retention_rate.asc()).limit(2)
                    )
                    weak_schedules = weak_result.scalars().all()
                    if weak_schedules:
                        change = {"add_node_ids": [str(ws.node_id) for ws in weak_schedules]}
                        await DailyTaskService.adjust_task(db, task_id, trigger_type, change)

        await db.commit()
        await db.refresh(event)
        return event

    @staticmethod
    async def record_outcome(
        db: AsyncSession,
        event_id: uuid.UUID,
        user_accepted: bool,
        outcome_score: float | None = None,
    ) -> AdaptiveEvent:
        """记录调整效果"""
        result = await db.execute(select(AdaptiveEvent).where(AdaptiveEvent.id == event_id))
        event = result.scalar_one_or_none()
        if event:
            event.user_accepted = user_accepted
            event.outcome_score = outcome_score
            await db.commit()
            await db.refresh(event)
        return event

    @staticmethod
    async def get_events(
        db: AsyncSession,
        user_id: uuid.UUID,
        limit: int = 20,
    ) -> list[AdaptiveEvent]:
        """获取调整事件历史"""
        result = await db.execute(
            select(AdaptiveEvent)
            .where(AdaptiveEvent.user_id == user_id)
            .order_by(AdaptiveEvent.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
