"""每日任务与学习计划服务"""
import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.study import StudyPlan, DailyTask, LearningStreak, ReviewSchedule
from app.models.kb import KBNode
from app.models.learning import LearningRecord
from app.services.srs_service import SRSService


class StudyPlanService:
    """学习计划服务"""

    @staticmethod
    async def create_plan(
        db: AsyncSession,
        user_id: uuid.UUID,
        kb_id: uuid.UUID,
        title: str,
        estimated_days: int = 14,
    ) -> StudyPlan:
        """创建学习计划"""
        # 统计知识库节点数
        result = await db.execute(select(KBNode).where(KBNode.kb_id == kb_id))
        nodes = result.scalars().all()
        total_nodes = len(nodes)

        plan = StudyPlan(
            user_id=user_id,
            kb_id=kb_id,
            title=title,
            total_nodes=total_nodes,
            estimated_days=estimated_days,
            start_date=date.today(),
            target_end_date=date.today() + timedelta(days=estimated_days),
            status="active",
        )
        db.add(plan)
        await db.commit()
        await db.refresh(plan)
        return plan

    @staticmethod
    async def get_active_plan(db: AsyncSession, user_id: uuid.UUID, kb_id: uuid.UUID | None = None) -> StudyPlan | None:
        """获取当前活跃计划"""
        query = select(StudyPlan).where(
            StudyPlan.user_id == user_id,
            StudyPlan.status == "active",
        )
        if kb_id:
            query = query.where(StudyPlan.kb_id == kb_id)
        query = query.order_by(StudyPlan.created_at.desc())
        result = await db.execute(query)
        return result.scalar_one_or_none()

    @staticmethod
    async def update_progress(db: AsyncSession, plan_id: uuid.UUID) -> StudyPlan:
        """更新计划进度"""
        result = await db.execute(select(StudyPlan).where(StudyPlan.id == plan_id))
        plan = result.scalar_one_or_none()
        if plan is None:
            return None

        # 统计已完成和已掌握节点数
        nodes_result = await db.execute(select(KBNode).where(KBNode.kb_id == plan.kb_id))
        nodes = nodes_result.scalars().all()
        plan.completed_nodes = sum(1 for n in nodes if n.status in ("mastered", "review"))
        plan.mastered_nodes = sum(1 for n in nodes if n.status == "mastered")

        # 自动判断阶段
        if plan.mastered_nodes >= plan.total_nodes * 0.7:
            plan.current_phase = "practice"
        elif plan.mastered_nodes >= plan.total_nodes * 0.3:
            plan.current_phase = "advanced"
        else:
            plan.current_phase = "foundation"

        # 检查是否完成
        if plan.mastered_nodes >= plan.total_nodes * 0.9:
            plan.status = "completed"

        plan.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(plan)
        return plan

    @staticmethod
    async def adjust_plan(db: AsyncSession, plan_id: uuid.UUID, reason: str = "") -> StudyPlan:
        """调整学习计划"""
        result = await db.execute(select(StudyPlan).where(StudyPlan.id == plan_id))
        plan = result.scalar_one_or_none()
        if plan is None:
            return None
        plan.adjustment_count += 1
        plan.last_adjusted = datetime.utcnow()
        plan.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(plan)
        return plan


class DailyTaskService:
    """每日任务服务"""

    @staticmethod
    async def get_today_task(db: AsyncSession, user_id: uuid.UUID) -> DailyTask | None:
        """获取今日任务"""
        today = date.today()
        result = await db.execute(
            select(DailyTask).where(
                DailyTask.user_id == user_id,
                DailyTask.task_date == today,
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def update_task_completion(db: AsyncSession, user_id: uuid.UUID, node_id: str) -> DailyTask | None:
        """更新今日任务的完成状态"""
        today = date.today()
        result = await db.execute(
            select(DailyTask).where(
                DailyTask.user_id == user_id,
                DailyTask.task_date == today,
            )
        )
        task = result.scalar_one_or_none()
        if task:
            completed = list(task.completed_node_ids or [])
            if node_id not in completed:
                completed.append(node_id)
                task.completed_node_ids = completed
                # 检查是否全部完成
                if set(completed) >= set(task.node_ids or []):
                    task.status = "completed"
                await db.commit()
                await db.refresh(task)
        return task

    @staticmethod
    async def sync_task_with_learning_path(db: AsyncSession, user_id: uuid.UUID) -> DailyTask | None:
        """同步今日任务与学习路径的完成状态"""
        today = date.today()
        result = await db.execute(
            select(DailyTask).where(
                DailyTask.user_id == user_id,
                DailyTask.task_date == today,
            )
        )
        task = result.scalar_one_or_none()
        if not task:
            return None

        # 获取学习路径中已完成的文档对应的nodeId
        from app.models.learning import LearningPath, PathDocument
        from app.models.kb import KBNode
        
        path_result = await db.execute(
            select(LearningPath).where(
                LearningPath.user_id == user_id,
                LearningPath.status == "active",
            )
        )
        path = path_result.scalar_one_or_none()
        if not path:
            return task

        # 获取已完成的PathDocument
        completed_docs_result = await db.execute(
            select(PathDocument).where(
                PathDocument.path_id == path.id,
                PathDocument.is_completed == True,
            )
        )
        completed_docs = completed_docs_result.scalars().all()
        
        # 获取这些文档对应的nodeId
        completed_node_ids = [str(doc.node_id) for doc in completed_docs]
        
        # 同步到今日任务
        current_completed = list(task.completed_node_ids or [])
        updated = False
        for node_id in completed_node_ids:
            if node_id in (task.node_ids or []) and node_id not in current_completed:
                current_completed.append(node_id)
                updated = True
        
        if updated:
            task.completed_node_ids = current_completed
            # 检查是否全部完成
            if set(current_completed) >= set(task.node_ids or []):
                task.status = "completed"
            await db.commit()
            await db.refresh(task)
        
        return task

    @staticmethod
    async def generate_daily_task(
        db: AsyncSession,
        user_id: uuid.UUID,
        plan_id: uuid.UUID | None = None,
    ) -> DailyTask:
        """生成每日任务（新学 + 复习混合编排）"""
        today = date.today()

        # 检查今日是否已有任务
        existing = await DailyTaskService.get_today_task(db, user_id)
        if existing:
            return existing

        # 获取到期复习项
        due_reviews = await SRSService.get_due_reviews(db, user_id)
        review_node_ids = [str(r.node_id) for r in due_reviews]
        review_priorities = [round(1 - r.retention_rate, 3) for r in due_reviews]

        # 获取活跃计划对应的KB
        kb_filter = None
        if plan_id:
            plan_result = await db.execute(select(StudyPlan).where(StudyPlan.id == plan_id))
            plan = plan_result.scalar_one_or_none()
            if plan:
                kb_filter = plan.kb_id
        
        # 如果没有plan_id，尝试获取用户当前活跃计划
        if not kb_filter:
            active_plan_result = await db.execute(
                select(StudyPlan).where(
                    StudyPlan.user_id == user_id,
                    StudyPlan.status == "active",
                ).order_by(StudyPlan.created_at.desc()).limit(1)
            )
            active_plan = active_plan_result.scalar_one_or_none()
            if active_plan:
                kb_filter = active_plan.kb_id

        # 获取待学习节点（如果指定了KB，则只获取该KB的节点）
        new_query = select(KBNode).where(KBNode.status == "new")
        if kb_filter:
            new_query = new_query.where(KBNode.kb_id == kb_filter)
        new_query = new_query.limit(3)
        new_nodes_result = await db.execute(new_query)
        new_nodes = new_nodes_result.scalars().all()
        new_node_ids = [str(n.id) for n in new_nodes]
        new_priorities = [round(n.importance / 5, 3) for n in new_nodes]

        # 混合编排：复习优先
        all_node_ids = review_node_ids + new_node_ids
        all_priorities = review_priorities + new_priorities

        # 确定任务类型
        if review_node_ids and new_node_ids:
            task_type = "mixed"
        elif review_node_ids:
            task_type = "review"
        elif new_node_ids:
            task_type = "new_learn"
        else:
            task_type = "mixed"

        estimated_minutes = len(review_node_ids) * 10 + len(new_node_ids) * 15

        task = DailyTask(
            user_id=user_id,
            plan_id=plan_id,
            task_date=today,
            task_type=task_type,
            node_ids=all_node_ids,
            priority_scores=all_priorities,
            estimated_minutes=estimated_minutes,
            status="pending",
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)
        return task

    @staticmethod
    async def start_task(db: AsyncSession, task_id: uuid.UUID) -> DailyTask:
        """开始执行任务"""
        result = await db.execute(select(DailyTask).where(DailyTask.id == task_id))
        task = result.scalar_one_or_none()
        if task:
            task.status = "in_progress"
            await db.commit()
            await db.refresh(task)
        return task

    @staticmethod
    async def complete_node_in_task(
        db: AsyncSession,
        task_id: uuid.UUID,
        node_id: uuid.UUID,
        actual_minutes: int = 0,
    ) -> DailyTask:
        """标记任务中某个节点完成"""
        result = await db.execute(select(DailyTask).where(DailyTask.id == task_id))
        task = result.scalar_one_or_none()
        if task:
            completed = list(task.completed_node_ids or [])
            if str(node_id) not in completed:
                completed.append(str(node_id))
            task.completed_node_ids = completed
            task.actual_minutes = (task.actual_minutes or 0) + actual_minutes

            # 检查是否全部完成
            if set(completed) >= set(task.node_ids or []):
                task.status = "completed"
                task.completed_at = datetime.utcnow()

            await db.commit()
            await db.refresh(task)
        return task

    @staticmethod
    async def adjust_task(
        db: AsyncSession,
        task_id: uuid.UUID,
        reason: str,
        change: dict,
    ) -> DailyTask:
        """自适应调整当日任务"""
        result = await db.execute(select(DailyTask).where(DailyTask.id == task_id))
        task = result.scalar_one_or_none()
        if task:
            adjustments = list(task.adjustments or [])
            adjustments.append({
                "time": datetime.utcnow().isoformat(),
                "reason": reason,
                "change": change,
            })
            task.adjustments = adjustments

            # 应用调整
            if change.get("add_node_ids"):
                node_ids = list(task.node_ids or [])
                node_ids.extend(change["add_node_ids"])
                task.node_ids = node_ids
            if change.get("remove_node_ids"):
                node_ids = list(task.node_ids or [])
                task.node_ids = [n for n in node_ids if n not in change["remove_node_ids"]]
            if change.get("estimated_minutes"):
                task.estimated_minutes = change["estimated_minutes"]

            await db.commit()
            await db.refresh(task)
        return task

    @staticmethod
    async def get_calendar_data(db: AsyncSession, user_id: uuid.UUID, month: date) -> list[dict]:
        """获取月度日历数据"""
        start = month.replace(day=1)
        if month.month == 12:
            end = month.replace(year=month.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end = month.replace(month=month.month + 1, day=1) - timedelta(days=1)

        result = await db.execute(
            select(DailyTask).where(
                DailyTask.user_id == user_id,
                DailyTask.task_date >= start,
                DailyTask.task_date <= end,
            )
        )
        tasks = result.scalars().all()

        calendar = []
        current = start
        while current <= end:
            day_tasks = [t for t in tasks if t.task_date == current]
            calendar.append({
                "date": current.isoformat(),
                "hasTask": len(day_tasks) > 0,
                "status": day_tasks[0].status if day_tasks else None,
                "completedCount": sum(len(t.completed_node_ids or []) for t in day_tasks),
                "totalCount": sum(len(t.node_ids or []) for t in day_tasks),
            })
            current += timedelta(days=1)
        return calendar


class StreakService:
    """学习连续性服务"""

    @staticmethod
    async def get_or_create(db: AsyncSession, user_id: uuid.UUID) -> LearningStreak:
        result = await db.execute(
            select(LearningStreak).where(LearningStreak.user_id == user_id)
        )
        streak = result.scalar_one_or_none()
        if streak is None:
            streak = LearningStreak(user_id=user_id)
            db.add(streak)
            await db.flush()
        return streak

    @staticmethod
    async def record_study_day(db: AsyncSession, user_id: uuid.UUID) -> LearningStreak:
        """记录今日学习，更新连续天数"""
        streak = await StreakService.get_or_create(db, user_id)
        today = date.today()

        if streak.last_study_date == today:
            return streak

        if streak.last_study_date == today - timedelta(days=1):
            streak.current_streak += 1
        elif streak.last_study_date and streak.last_study_date < today - timedelta(days=1):
            streak.current_streak = 1
        else:
            streak.current_streak = 1

        streak.longest_streak = max(streak.longest_streak, streak.current_streak)
        streak.last_study_date = today
        streak.total_study_days += 1

        # 更新周进度
        if streak.last_study_date and streak.last_study_date.isocalendar()[1] == today.isocalendar()[1]:
            pass  # 同一周内
        else:
            streak.weekly_progress = 0
        streak.weekly_progress += 1

        streak.updated_at = datetime.utcnow()
        await db.commit()
        await db.refresh(streak)
        return streak
