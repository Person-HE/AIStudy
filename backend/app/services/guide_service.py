import uuid
from datetime import datetime, timedelta
from sqlalchemy import select, func as sa_func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.guide import GuidedSession, BehaviorSignal
from app.models.user import UserProfile
from app.models.kb import KnowledgeBase, KBNode
from app.models.learning import LearningPath, PathDocument, MicroGoal
from app.models.assessment import AssessmentSession
from app.models.behavior import BehaviorLog
from app.models.note import Note


class GuideService:
    """Core service for managing guided learning sessions."""

    # ── Session CRUD ──

    @staticmethod
    async def get_active_session(db: AsyncSession, user_id: uuid.UUID) -> GuidedSession | None:
        result = await db.execute(
            select(GuidedSession)
            .where(GuidedSession.user_id == user_id, GuidedSession.current_step != "DONE")
            .order_by(GuidedSession.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def create_session(db: AsyncSession, user_id: uuid.UUID, kb_id: uuid.UUID | None = None) -> GuidedSession:
        session = GuidedSession(
            user_id=user_id,
            kb_id=kb_id,
            current_step="INIT",
            step_status="pending",
            step_start_time=datetime.utcnow(),
            completed_steps=0,
            total_steps=11,
        )
        db.add(session)
        await db.commit()
        await db.refresh(session)
        return session

    @staticmethod
    async def update_step(
        db: AsyncSession,
        session: GuidedSession,
        step: str,
        status: str = "pending",
        guide_message: str = "",
        target_page: str | None = None,
        action_hint: dict | None = None,
        estimated_duration: int = 0,
        deadline_minutes: int = 0,
        api_call: dict | None = None,
    ):
        # Record previous step in history
        if session.current_step and session.current_step != "INIT":
            history = list(session.step_history or [])
            history.append({
                "step": session.current_step,
                "status": session.step_status,
                "completed_at": datetime.utcnow().isoformat(),
                "completion_score": session.completion_score,
            })
            session.step_history = history

        session.current_step = step
        session.step_status = status
        session.step_start_time = datetime.utcnow()
        session.guide_message = guide_message
        session.target_page = target_page
        session.action_hint = action_hint
        session.estimated_duration = estimated_duration
        session.completion_score = 0
        session.reminder_count = 0
        session.behavior_signals = {}
        session.api_call = api_call
        session.waiting_since = datetime.utcnow() if status == "waiting" else None

        if deadline_minutes > 0:
            session.step_deadline = datetime.utcnow() + timedelta(minutes=deadline_minutes)
        else:
            session.step_deadline = None

        if status == "completed":
            session.completed_steps = (session.completed_steps or 0) + 1

        await db.commit()
        await db.refresh(session)

    # ── Behavior Signals ──

    @staticmethod
    async def record_signal(db: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID, signal_type: str, signal_data: dict):
        signal = BehaviorSignal(
            user_id=user_id,
            guided_session_id=session_id,
            signal_type=signal_type,
            signal_data=signal_data,
        )
        db.add(signal)
        await db.commit()

    @staticmethod
    async def aggregate_signals(db: AsyncSession, session: GuidedSession) -> dict:
        result = await db.execute(
            select(BehaviorSignal)
            .where(BehaviorSignal.guided_session_id == session.id)
            .order_by(BehaviorSignal.created_at.desc())
            .limit(50)
        )
        signals = result.scalars().all()

        aggregated = {
            "page_view": False,
            "time_on_page": 0,
            "scroll_depth": 0,
            "interactions": 0,
            "cards_viewed": 0,
            "cards_total": 0,
            "questions_asked": 0,
            "notes_written": 0,
            "goal_completed": False,
        }

        for s in signals:
            data = s.signal_data or {}
            st = s.signal_type
            if st == "page_view":
                aggregated["page_view"] = True
            elif st == "time_spent":
                aggregated["time_on_page"] += data.get("seconds", 0)
            elif st == "scroll":
                aggregated["scroll_depth"] = max(aggregated["scroll_depth"], data.get("depth", 0))
            elif st == "interaction":
                aggregated["interactions"] += 1
            elif st == "card_view":
                aggregated["cards_viewed"] += 1
            elif st == "question":
                aggregated["questions_asked"] += 1
            elif st == "note":
                aggregated["notes_written"] += 1
            elif st == "goal_complete":
                aggregated["goal_completed"] = True

        session.behavior_signals = aggregated
        await db.commit()
        return aggregated

    @staticmethod
    def calculate_completion(signals: dict, step: str) -> float:
        """Calculate step completion score based on signals."""
        score = 0.0

        if step in ("KB_CREATION", "KB_REVIEW"):
            if signals.get("page_view"):
                score += 0.2
            if signals.get("time_on_page", 0) > 30:
                score += 0.2
            if signals.get("scroll_depth", 0) > 50:
                score += 0.2
            if signals.get("interactions", 0) > 0:
                score += 0.2
            if signals.get("goal_completed"):
                score += 0.2

        elif step in ("FIRST_GOAL_STUDY", "GOAL_STUDY"):
            if signals.get("page_view"):
                score += 0.1
            if signals.get("time_on_page", 0) > 60:
                score += 0.2
            if signals.get("scroll_depth", 0) > 70:
                score += 0.15
            if signals.get("cards_viewed", 0) > 0:
                score += 0.15
            if signals.get("interactions", 0) > 1:
                score += 0.1
            if signals.get("questions_asked", 0) > 0:
                score += 0.1
            if signals.get("goal_completed"):
                score += 0.2

        elif step == "ASSESSMENT":
            if signals.get("goal_completed"):
                score = 1.0
            elif signals.get("interactions", 0) > 0:
                score = 0.3

        elif step == "NOTE_CREATION":
            if signals.get("notes_written", 0) > 0:
                score += 0.5
            if signals.get("time_on_page", 0) > 120:
                score += 0.3
            if signals.get("goal_completed"):
                score += 0.2

        else:
            if signals.get("page_view"):
                score += 0.3
            if signals.get("time_on_page", 0) > 30:
                score += 0.3
            if signals.get("goal_completed"):
                score += 0.4

        return min(score, 1.0)

    # ── Context Building ──

    @staticmethod
    async def build_decision_context(db: AsyncSession, user_id: uuid.UUID, session: GuidedSession) -> dict:
        ctx = {
            "current_step": session.current_step,
            "step_status": session.step_status,
            "completion_score": session.completion_score,
            "behavior_signals": session.behavior_signals or {},
            "reminder_count": session.reminder_count or 0,
            "completed_steps": session.completed_steps or 0,
            "total_steps": session.total_steps or 11,
            "session_duration_minutes": 0,
        }

        if session.step_start_time:
            delta = datetime.utcnow() - session.step_start_time
            ctx["session_duration_minutes"] = round(delta.total_seconds() / 60, 1)

        # User profile
        result = await db.execute(select(UserProfile).where(UserProfile.user_id == user_id))
        profile = result.scalar_one_or_none()
        if profile:
            ctx["user_profile"] = {
                "learning_status": profile.learning_status,
                "pain_points": profile.pain_points,
                "schedule": profile.schedule,
                "preferences": profile.preferences,
            }

        # KB status
        if session.kb_id:
            result = await db.execute(select(KBNode).where(KBNode.kb_id == session.kb_id))
            nodes = result.scalars().all()
            ctx["kb_summary"] = {
                "total_nodes": len(nodes),
                "statuses": {},
            }
            for n in nodes:
                s = n.status or "new"
                ctx["kb_summary"]["statuses"][s] = ctx["kb_summary"]["statuses"].get(s, 0) + 1

            # Learning path status
            result = await db.execute(
                select(LearningPath).where(LearningPath.kb_id == session.kb_id)
            )
            path = result.scalar_one_or_none()
            if path:
                result = await db.execute(
                    select(MicroGoal).join(PathDocument, PathDocument.id == MicroGoal.document_id)
                    .where(PathDocument.path_id == path.id)
                )
                goals = result.scalars().all()
                completed = sum(1 for g in goals if g.is_completed)
                ctx["learning_path"] = {
                    "has_path": True,
                    "total_goals": len(goals),
                    "completed_goals": completed,
                }
            else:
                ctx["learning_path"] = {"has_path": False}

        # Recent assessments
        result = await db.execute(
            select(AssessmentSession)
            .where(AssessmentSession.user_id == user_id)
            .order_by(AssessmentSession.created_at.desc())
            .limit(5)
        )
        assessments = result.scalars().all()
        ctx["recent_assessments"] = [
            {"mode": a.mode, "score": a.score, "created_at": a.created_at.isoformat() if a.created_at else None}
            for a in assessments
        ]

        # Recent notes
        result = await db.execute(
            select(Note)
            .where(Note.user_id == user_id)
            .order_by(Note.created_at.desc())
            .limit(5)
        )
        notes = result.scalars().all()
        ctx["recent_notes"] = [
            {"content": (n.content or "")[:200], "has_ai_review": n.ai_review is not None}
            for n in notes
        ]

        # Time context
        now = datetime.utcnow()
        ctx["current_hour"] = now.hour
        ctx["is_weekend"] = now.weekday() >= 5

        # Streak
        from app.models.behavior import BehaviorLog
        result = await db.execute(
            select(BehaviorLog)
            .where(BehaviorLog.user_id == user_id, BehaviorLog.action_type == "study_session")
            .order_by(BehaviorLog.timestamp.desc())
            .limit(30)
        )
        logs = result.scalars().all()
        ctx["recent_study_count"] = len(logs)

        session.decision_context = ctx
        await db.commit()
        return ctx

    # ── Steps ──

    STEPS = [
        "INIT",
        "PROFILE_SETUP",
        "KB_CREATION",
        "KB_REVIEW",
        "PATH_GENERATION",
        "FIRST_GOAL_STUDY",
        "FIRST_ASSESSMENT",
        "CONTINUE_OR_GAP",
        "DEEP_ASSESSMENT",
        "NOTE_CREATION",
        "NOTE_REVIEW",
        "DAILY_SCHEDULE",
        "DONE",
    ]

    @staticmethod
    def get_next_step(current: str, context: dict) -> str:
        """Determine next step based on context (used as fallback)."""
        idx = GuideService.STEPS.index(current) if current in GuideService.STEPS else 0
        if idx < len(GuideService.STEPS) - 1:
            return GuideService.STEPS[idx + 1]
        return "DONE"
