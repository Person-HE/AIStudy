import uuid
from datetime import datetime, date

from sqlalchemy import String, Float, Integer, ForeignKey, CheckConstraint
from sqlalchemy.sql import func

from app.models.base import Base, Mapped, mapped_column
from app.models.types import UUID, JSONB, json_server_default


class ReviewSchedule(Base):
    """间隔重复复习调度表 - 基于 SM-2 算法"""
    __tablename__ = "review_schedules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    node_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("kb_nodes.id", ondelete="CASCADE"), nullable=False)

    # SM-2 算法核心字段
    repetition: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5, server_default="2.5")
    interval: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_review: Mapped[datetime | None] = mapped_column(nullable=True)

    # 掌握度评估
    mastery_level: Mapped[float] = mapped_column(Float, default=0.0, server_default="0.0")
    last_quality: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_reviews: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # 遗忘概率预测
    retention_rate: Mapped[float] = mapped_column(Float, default=1.0, server_default="1.0")

    # 状态: new/learning/matured/lapsed
    status: Mapped[str] = mapped_column(String(20), default="new", server_default="new")
    last_reviewed: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class StudyPlan(Base):
    """长期学习计划"""
    __tablename__ = "study_plans"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kb_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)

    title: Mapped[str] = mapped_column(String(500), nullable=False)
    total_nodes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    estimated_days: Mapped[int] = mapped_column(Integer, default=14, server_default="14")
    start_date: Mapped[date | None] = mapped_column(nullable=True)
    target_end_date: Mapped[date | None] = mapped_column(nullable=True)

    # 进度
    completed_nodes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    mastered_nodes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    current_phase: Mapped[str] = mapped_column(String(20), default="foundation", server_default="foundation")

    # 状态: active/paused/completed/overdue
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    last_adjusted: Mapped[datetime | None] = mapped_column(nullable=True)
    adjustment_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class DailyTask(Base):
    """每日学习任务"""
    __tablename__ = "daily_tasks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("study_plans.id", ondelete="SET NULL"), nullable=True)
    task_date: Mapped[date] = mapped_column(nullable=False)

    # 任务类型: new_learn/review/assessment/gap_fill/mixed
    task_type: Mapped[str] = mapped_column(String(20), default="mixed", server_default="mixed")
    node_ids: Mapped[list] = mapped_column(JSONB, default=list, server_default=json_server_default("[]"))
    priority_scores: Mapped[list] = mapped_column(JSONB, default=list, server_default=json_server_default("[]"))
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=30, server_default="30")

    # 执行状态: pending/in_progress/completed/skipped
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    completed_node_ids: Mapped[list] = mapped_column(JSONB, default=list, server_default=json_server_default("[]"))
    actual_minutes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # 自适应调整记录
    adjustments: Mapped[list] = mapped_column(JSONB, default=list, server_default=json_server_default("[]"))

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(nullable=True)


class LearningStreak(Base):
    """学习连续性记录"""
    __tablename__ = "learning_streaks"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    current_streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    longest_streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_study_date: Mapped[date | None] = mapped_column(nullable=True)
    total_study_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    weekly_goal: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    weekly_progress: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class AdaptiveEvent(Base):
    """自适应调整事件"""
    __tablename__ = "adaptive_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    task_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("daily_tasks.id", ondelete="SET NULL"), nullable=True)

    # 触发: struggle/rush/idle/score_drop/mastery_jump/review_backlog
    trigger_type: Mapped[str] = mapped_column(String(30), nullable=False)
    trigger_data: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=json_server_default("{}"))

    # 调整: adjust_difficulty/insert_review/split_task/switch_mode/adjust_plan
    action_type: Mapped[str] = mapped_column(String(30), nullable=False)
    action_data: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=json_server_default("{}"))

    # 效果追踪
    user_accepted: Mapped[bool | None] = mapped_column(nullable=True)
    outcome_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
