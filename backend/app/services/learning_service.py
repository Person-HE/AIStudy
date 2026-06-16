import uuid
from datetime import datetime

from sqlalchemy import select, func as sa_func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.learning import LearningRecord, MicroGoal
from app.models.behavior import QAHistory
from app.models.note import Note


class LearningService:

    @staticmethod
    async def complete_goal(db: AsyncSession, goal_id: uuid.UUID) -> dict:
        result = await db.execute(select(MicroGoal).where(MicroGoal.id == goal_id))
        goal = result.scalar_one_or_none()
        if goal is None:
            return {"success": False, "documentCompleted": False}
        goal.is_completed = True
        await db.flush()

        count_result = await db.execute(
            select(sa_func.count()).select_from(MicroGoal).where(
                MicroGoal.document_id == goal.document_id,
                MicroGoal.is_completed == False,
            )
        )
        remaining = count_result.scalar()
        document_completed = remaining == 0
        await db.commit()
        return {"success": True, "documentCompleted": document_completed}

    @staticmethod
    async def save_note(db: AsyncSession, user_id: uuid.UUID, node_id: uuid.UUID, content: str) -> Note:
        result = await db.execute(
            select(Note).where(Note.user_id == user_id, Note.node_id == node_id)
        )
        note = result.scalar_one_or_none()
        if note is None:
            note = Note(user_id=user_id, node_id=node_id, content=content)
            db.add(note)
        else:
            note.content = content
            note.updated_at = datetime.utcnow()
        await db.flush()
        await db.commit()
        await db.refresh(note)
        return note

    @staticmethod
    async def get_qa_history(db: AsyncSession, user_id: uuid.UUID, node_id: uuid.UUID, limit: int = 20) -> list[QAHistory]:
        result = await db.execute(
            select(QAHistory)
            .where(QAHistory.user_id == user_id, QAHistory.node_id == node_id)
            .order_by(QAHistory.timestamp.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    @staticmethod
    async def save_qa_record(db: AsyncSession, user_id: uuid.UUID, node_id: uuid.UUID, question: str, answer: str) -> QAHistory:
        record = QAHistory(user_id=user_id, node_id=node_id, question=question, answer=answer)
        db.add(record)
        await db.flush()
        await db.commit()
        await db.refresh(record)
        return record

    @staticmethod
    async def get_learning_records(db: AsyncSession, user_id: uuid.UUID, limit: int = 20) -> list[LearningRecord]:
        result = await db.execute(
            select(LearningRecord)
            .where(LearningRecord.user_id == user_id)
            .order_by(LearningRecord.last_accessed.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    @staticmethod
    async def update_learning_record(db: AsyncSession, user_id: uuid.UUID, node_id: uuid.UUID, status: str, time_spent: int = 0) -> LearningRecord:
        result = await db.execute(
            select(LearningRecord).where(LearningRecord.user_id == user_id, LearningRecord.node_id == node_id)
        )
        record = result.scalar_one_or_none()
        if record is None:
            record = LearningRecord(user_id=user_id, node_id=node_id, status=status, time_spent=time_spent)
            db.add(record)
        else:
            record.status = status
            record.time_spent = record.time_spent + time_spent
            record.last_accessed = datetime.utcnow()
        await db.flush()
        await db.commit()
        await db.refresh(record)
        return record
