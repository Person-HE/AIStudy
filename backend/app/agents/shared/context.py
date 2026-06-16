from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import UserProfile
from app.models.kb import KBNode
from app.models.learning import LearningRecord
from app.models.assessment import AssessmentSession
from app.models.behavior import QAHistory, BehaviorLog
from app.models.note import Note


@dataclass
class AgentContext:
    user_profile: dict | None = None
    kb_nodes: list[dict] = field(default_factory=list)
    current_node: dict | None = None
    learning_history: list[dict] = field(default_factory=list)
    assessment_history: list[dict] = field(default_factory=list)
    qa_history: list[dict] = field(default_factory=list)
    behavior_summary: dict = field(default_factory=dict)
    rag_context: list[str] = field(default_factory=list)
    companion_state: dict | None = None


async def build_agent_context(state: dict, db: AsyncSession) -> AgentContext:
    user_id = state.get("user_id")
    kb_id = state.get("kb_id")
    current_node_id = state.get("current_node_id")

    user_profile = None
    if user_id:
        import uuid
        try:
            uid = uuid.UUID(user_id)
            result = await db.execute(select(UserProfile).where(UserProfile.user_id == uid))
            profile = result.scalar_one_or_none()
            if profile:
                user_profile = {
                    "learning_status": profile.learning_status,
                    "pain_points": profile.pain_points,
                    "schedule": profile.schedule,
                    "preferences": profile.preferences,
                }
        except (ValueError, Exception):
            pass

    kb_nodes = []
    if kb_id:
        import uuid
        try:
            kid = uuid.UUID(kb_id)
            result = await db.execute(select(KBNode).where(KBNode.kb_id == kid))
            nodes = result.scalars().all()
            kb_nodes = [
                {
                    "id": str(node.id),
                    "title": node.title,
                    "content": node.content,
                    "importance": node.importance,
                    "difficulty": node.difficulty,
                    "status": node.status,
                    "tags": node.tags,
                    "parent_id": str(node.parent_id) if node.parent_id else None,
                }
                for node in nodes
            ]
        except (ValueError, Exception):
            pass

    current_node = None
    if current_node_id:
        import uuid
        try:
            nid = uuid.UUID(current_node_id)
            result = await db.execute(select(KBNode).where(KBNode.id == nid))
            node = result.scalar_one_or_none()
            if node:
                current_node = {
                    "id": str(node.id),
                    "title": node.title,
                    "content": node.content,
                    "importance": node.importance,
                    "difficulty": node.difficulty,
                    "status": node.status,
                    "tags": node.tags,
                }
        except (ValueError, Exception):
            pass

    learning_history = []
    if user_id:
        import uuid
        try:
            uid = uuid.UUID(user_id)
            result = await db.execute(
                select(LearningRecord)
                .where(LearningRecord.user_id == uid)
                .order_by(LearningRecord.last_accessed.desc())
                .limit(20)
            )
            records = result.scalars().all()
            learning_history = [
                {
                    "id": str(r.id),
                    "node_id": str(r.node_id),
                    "status": r.status,
                    "time_spent": r.time_spent,
                    "last_accessed": r.last_accessed.isoformat() if r.last_accessed else None,
                }
                for r in records
            ]
        except (ValueError, Exception):
            pass

    assessment_history = []
    if user_id and kb_id:
        import uuid
        try:
            uid = uuid.UUID(user_id)
            kid = uuid.UUID(kb_id)
            result = await db.execute(
                select(AssessmentSession)
                .where(AssessmentSession.user_id == uid, AssessmentSession.kb_id == kid)
                .order_by(AssessmentSession.created_at.desc())
            )
            sessions = result.scalars().all()
            assessment_history = [
                {
                    "id": str(s.id),
                    "mode": s.mode,
                    "difficulty": s.difficulty,
                    "score": s.score,
                    "details": s.details,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                }
                for s in sessions
            ]
        except (ValueError, Exception):
            pass

    qa_history_list = []
    if user_id and current_node_id:
        import uuid
        try:
            uid = uuid.UUID(user_id)
            nid = uuid.UUID(current_node_id)
            result = await db.execute(
                select(QAHistory)
                .where(QAHistory.user_id == uid, QAHistory.node_id == nid)
                .order_by(QAHistory.timestamp.desc())
                .limit(20)
            )
            qas = result.scalars().all()
            qa_history_list = [
                {
                    "id": str(q.id),
                    "question": q.question,
                    "answer": q.answer,
                    "timestamp": q.timestamp.isoformat() if q.timestamp else None,
                }
                for q in qas
            ]
        except (ValueError, Exception):
            pass

    behavior_summary = {}
    if user_id:
        import uuid
        try:
            uid = uuid.UUID(user_id)
            result = await db.execute(
                select(BehaviorLog)
                .where(BehaviorLog.user_id == uid)
                .order_by(BehaviorLog.timestamp.desc())
                .limit(100)
            )
            logs = result.scalars().all()
            action_counts: dict[str, int] = {}
            for log in logs:
                action_counts[log.action_type] = action_counts.get(log.action_type, 0) + 1
            behavior_summary = {"total_actions": len(logs), "action_counts": action_counts}
        except (ValueError, Exception):
            pass

    rag_context: list[str] = []

    return AgentContext(
        user_profile=user_profile,
        kb_nodes=kb_nodes,
        current_node=current_node,
        learning_history=learning_history,
        assessment_history=assessment_history,
        qa_history=qa_history_list,
        behavior_summary=behavior_summary,
        rag_context=rag_context,
        companion_state=state,
    )


def context_to_text(context: AgentContext) -> str:
    parts = []

    if context.user_profile:
        parts.append(f"== User Profile ==\n{context.user_profile}")

    if context.kb_nodes:
        parts.append("== Knowledge Base Nodes ==")
        for node in context.kb_nodes:
            parts.append(
                f"- [{node.get('status', '?')}] {node.get('title', '')} "
                f"(importance={node.get('importance')}, difficulty={node.get('difficulty')})"
            )

    if context.current_node:
        n = context.current_node
        parts.append(
            f"== Current Node ==\nTitle: {n.get('title', '')}\n"
            f"Content: {n.get('content', '')}\n"
            f"Status: {n.get('status')}, Importance: {n.get('importance')}, Difficulty: {n.get('difficulty')}"
        )

    if context.learning_history:
        parts.append("== Recent Learning ==")
        for r in context.learning_history:
            parts.append(f"- Node {r.get('node_id')}: {r.get('status')} ({r.get('time_spent', 0)}s)")

    if context.assessment_history:
        parts.append("== Assessment History ==")
        for a in context.assessment_history:
            parts.append(f"- {a.get('mode')} score={a.get('score')} difficulty={a.get('difficulty')}")

    if context.qa_history:
        parts.append("== Q&A History ==")
        for q in context.qa_history:
            parts.append(f"Q: {q.get('question')}\nA: {q.get('answer')}")

    if context.behavior_summary:
        parts.append(f"== Behavior Summary ==\n{context.behavior_summary}")

    if context.rag_context:
        parts.append("== Relevant Knowledge ==")
        for doc in context.rag_context:
            parts.append(f"- {doc}")

    if context.companion_state:
        parts.append(f"== Companion State ==\n{context.companion_state}")

    return "\n\n".join(parts)
