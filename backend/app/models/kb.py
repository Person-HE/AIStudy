import uuid
from datetime import datetime

from sqlalchemy import String, Text, SmallInteger, Integer, ForeignKey, CheckConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.models.base import Base, Mapped, mapped_column
from app.models.types import UUID, JSONB, json_server_default


class KnowledgeBase(Base):
    __tablename__ = "knowledge_bases"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    nodes: Mapped[list["KBNode"]] = relationship("KBNode", back_populates="knowledge_base", cascade="all, delete-orphan")


class KBNode(Base):
    __tablename__ = "kb_nodes"
    __table_args__ = (
        CheckConstraint("importance BETWEEN 1 AND 5", name="ck_kb_nodes_importance_range"),
        CheckConstraint("difficulty BETWEEN 1 AND 5", name="ck_kb_nodes_difficulty_range"),
        CheckConstraint("status IN ('new', 'learning', 'mastered', 'review', 'pending')", name="ck_kb_nodes_status_values"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kb_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("kb_nodes.id", ondelete="CASCADE"), nullable=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", server_default="")
    importance: Mapped[int] = mapped_column(SmallInteger, default=3, server_default="3")
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=3, server_default="3")
    status: Mapped[str] = mapped_column(String(20), default="new", server_default="new")
    tags: Mapped[list] = mapped_column(JSONB, default=list, server_default=json_server_default("[]"))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    knowledge_base: Mapped["KnowledgeBase"] = relationship("KnowledgeBase", back_populates="nodes")
    parent: Mapped["KBNode | None"] = relationship("KBNode", remote_side="KBNode.id", back_populates="children")
    children: Mapped[list["KBNode"]] = relationship("KBNode", back_populates="parent", cascade="all, delete-orphan")
