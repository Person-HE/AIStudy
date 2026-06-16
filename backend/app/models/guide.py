import uuid
from datetime import datetime

from sqlalchemy import String, Text, Integer, Float, ForeignKey
from sqlalchemy.sql import func

from app.models.base import Base, Mapped, mapped_column
from app.models.types import UUID, JSONB, json_server_default


class GuidedSession(Base):
    __tablename__ = "guided_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kb_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("knowledge_bases.id", ondelete="SET NULL"), nullable=True)

    # Current step tracking
    current_step: Mapped[str] = mapped_column(String(50), default="INIT", server_default="INIT")
    step_status: Mapped[str] = mapped_column(String(30), default="pending", server_default="pending")
    step_start_time: Mapped[datetime | None] = mapped_column(nullable=True)
    step_deadline: Mapped[datetime | None] = mapped_column(nullable=True)
    waiting_since: Mapped[datetime | None] = mapped_column(nullable=True)

    # Guide output (AI-generated)
    guide_message: Mapped[str] = mapped_column(Text, default="", server_default="")
    target_page: Mapped[str | None] = mapped_column(String(100), nullable=True)
    action_hint: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    estimated_duration: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # State
    step_history: Mapped[list] = mapped_column(JSONB, default=list, server_default=json_server_default("[]"))
    behavior_signals: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=json_server_default("{}"))
    completion_score: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    reminder_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_steps: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    completed_steps: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # Decision context (stored for LLM)
    decision_context: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=json_server_default("{}"))

    # AI decision: API to auto-execute
    api_call: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class BehaviorSignal(Base):
    __tablename__ = "behavior_signals"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    guided_session_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("guided_sessions.id", ondelete="SET NULL"), nullable=True)

    signal_type: Mapped[str] = mapped_column(String(50), nullable=False)
    signal_data: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=json_server_default("{}"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
