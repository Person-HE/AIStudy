from __future__ import annotations

import uuid
from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, ConfigDict

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.models.guide import GuidedSession
from app.services.guide_service import GuideService
from app.agents.guide_agent import GuideAgent
from app.agents.shared.context import AgentContext, build_agent_context

router = APIRouter(prefix="/guide", tags=["guide"])


# ── Schemas ──

class GuideStateResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    sessionId: str
    currentStep: str
    stepStatus: str
    guideMessage: str
    targetPage: str | None = None
    actionHint: dict | None = None
    estimatedDuration: int = 0
    completionScore: float = 0.0
    completedSteps: int = 0
    totalSteps: int = 11
    deadline: str | None = None
    reminderCount: int = 0
    behaviorSignals: dict = {}
    apiCall: dict | None = None


class GuideStartRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    kbId: str | None = None


class GuideHeartbeatRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    currentPath: str = ""
    scrollPercent: float = 0
    timeOnPage: int = 0
    cardsViewed: int = 0
    cardsTotal: int = 0
    interactions: int = 0
    lastInteraction: str = ""


class GuideConfirmRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    note: str | None = None


class GuideSkipRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    reason: str | None = None


# ── API Endpoints ──

@router.post("/start", response_model=GuideStateResponse)
async def start_guide(
    body: GuideStartRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Start or resume a guided learning session."""
    # Check for existing active session
    session = await GuideService.get_active_session(db, user.id)
    if session:
        # Resume existing session
        await GuideService.build_decision_context(db, user.id, session)
        agent = GuideAgent()
        agent_ctx = await build_agent_context({"user_id": str(user.id), "kb_id": str(session.kb_id) if session.kb_id else None}, db)
        decision = await agent.execute(agent_ctx, decision_context=session.decision_context, event_type="session_resume")
        await GuideService.update_step(
            db, session,
            step=session.current_step,
            status="in_progress",
            guide_message=decision.get("guide_message", "欢迎回来！继续上次的学习吧"),
            target_page=decision.get("target_page"),
            action_hint=decision.get("action_hint"),
            estimated_duration=decision.get("estimated_duration", 5),
            api_call=decision.get("api_call"),
        )
        return _session_to_response(session)

    # Create new session
    kb_id = uuid.UUID(body.kbId) if body.kbId else None
    session = await GuideService.create_session(db, user.id, kb_id)

    # Build context and get AI decision
    ctx = await GuideService.build_decision_context(db, user.id, session)
    agent_ctx = await build_agent_context({"user_id": str(user.id), "kb_id": str(kb_id) if kb_id else None}, db)
    agent = GuideAgent()
    decision = await agent.execute(agent_ctx, decision_context=ctx, event_type="session_start")

    # Determine starting step
    starting_step = decision.get("next_step", "INIT")
    if starting_step == "INIT":
        starting_step = "PROFILE_SETUP"

    await GuideService.update_step(
        db, session,
        step=starting_step,
        status="in_progress",
        guide_message=decision.get("guide_message", "你好！我是你的AI学习导师小莫，让我来帮你制定学习计划~"),
        target_page=decision.get("target_page"),
        action_hint=decision.get("action_hint"),
        estimated_duration=decision.get("estimated_duration", 5),
        deadline_minutes=decision.get("estimated_duration", 5),
        api_call=decision.get("api_call"),
    )

    return _session_to_response(session)


@router.get("/state", response_model=GuideStateResponse)
async def get_guide_state(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get current guide state."""
    session = await GuideService.get_active_session(db, user.id)
    if not session:
        return GuideStateResponse(
            sessionId="",
            currentStep="DONE",
            stepStatus="completed",
            guideMessage="没有进行中的学习引导",
            completedSteps=0,
            totalSteps=11,
        )
    return _session_to_response(session)


@router.post("/heartbeat")
async def guide_heartbeat(
    body: GuideHeartbeatRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Report behavior signals from frontend."""
    session = await GuideService.get_active_session(db, user.id)
    if not session:
        return {"success": False}

    signals = {}
    if body.currentPath:
        signals["signal_type"] = "page_view"
        signals["signal_data"] = {"path": body.currentPath}
    if body.timeOnPage > 0:
        await GuideService.record_signal(db, user.id, session.id, "time_spent", {"seconds": body.timeOnPage})
    if body.scrollPercent > 0:
        await GuideService.record_signal(db, user.id, session.id, "scroll", {"depth": body.scrollPercent})
    if body.interactions > 0:
        for _ in range(body.interactions):
            await GuideService.record_signal(db, user.id, session.id, "interaction", {})
    if body.cardsViewed > 0:
        for _ in range(body.cardsViewed):
            await GuideService.record_signal(db, user.id, session.id, "card_view", {})
    if body.currentPath:
        await GuideService.record_signal(db, user.id, session.id, "page_view", {"path": body.currentPath})

    # Aggregate and update completion
    aggregated = await GuideService.aggregate_signals(db, session)
    completion = GuideService.calculate_completion(aggregated, session.current_step)
    session.completion_score = completion
    await db.commit()

    return {"success": True, "completionScore": completion}


@router.post("/advance", response_model=GuideStateResponse)
async def advance_guide(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Advance to the next step (AI decides what that is)."""
    session = await GuideService.get_active_session(db, user.id)
    if not session:
        return GuideStateResponse(
            sessionId="", currentStep="DONE", stepStatus="completed",
            guideMessage="没有进行中的学习引导", completedSteps=0, totalSteps=11,
        )

    # Build context
    ctx = await GuideService.build_decision_context(db, user.id, session)
    agent_ctx = await build_agent_context(
        {"user_id": str(user.id), "kb_id": str(session.kb_id) if session.kb_id else None}, db
    )
    agent = GuideAgent()

    # Get AI decision for next step
    decision = await agent.execute(agent_ctx, decision_context=ctx, event_type="step_complete")
    next_step = decision.get("next_step", "")

    # Determine actual next step
    if not next_step or next_step == session.current_step:
        from app.services.guide_service import GuideService as GS
        next_step = GS.get_next_step(session.current_step, ctx)

    if next_step == "DONE":
        await GuideService.update_step(
            db, session, step="DONE", status="completed",
            guide_message=decision.get("guide_message", "恭喜！本次学习完成！"),
            target_page="/today",
            api_call=decision.get("api_call"),
        )
    else:
        await GuideService.update_step(
            db, session, step=next_step, status="in_progress",
            guide_message=decision.get("guide_message", f"进入下一步: {next_step}"),
            target_page=decision.get("target_page"),
            action_hint=decision.get("action_hint"),
            estimated_duration=decision.get("estimated_duration", 5),
            deadline_minutes=decision.get("estimated_duration", 5),
            api_call=decision.get("api_call"),
        )

    return _session_to_response(session)


@router.post("/confirm", response_model=GuideStateResponse)
async def confirm_step(
    body: GuideConfirmRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """User confirms current step is complete."""
    session = await GuideService.get_active_session(db, user.id)
    if not session:
        return GuideStateResponse(
            sessionId="", currentStep="DONE", stepStatus="completed",
            guideMessage="没有进行中的学习引导", completedSteps=0, totalSteps=11,
        )

    # Mark step as completed
    session.step_status = "completed"
    session.completion_score = 1.0
    session.completed_steps = (session.completed_steps or 0) + 1

    # Get AI completion response
    ctx = await GuideService.build_decision_context(db, user.id, session)
    agent_ctx = await build_agent_context(
        {"user_id": str(user.id), "kb_id": str(session.kb_id) if session.kb_id else None}, db
    )
    agent = GuideAgent()
    completion_resp = await agent.generate_completion_response(
        agent_ctx, session.current_step,
        {"completion_score": 1.0, "note": body.note, "signals": session.behavior_signals}
    )

    next_step = completion_resp.get("next_step", "")
    if not next_step:
        from app.services.guide_service import GuideService as GS
        next_step = GS.get_next_step(session.current_step, ctx)

    if next_step == "DONE":
        await GuideService.update_step(
            db, session, step="DONE", status="completed",
            guide_message=completion_resp.get("guide_message", "太棒了！全部完成了！"),
            target_page="/today",
            api_call=completion_resp.get("api_call"),
        )
    else:
        await GuideService.update_step(
            db, session, step=next_step, status="in_progress",
            guide_message=completion_resp.get("guide_message", "好的，继续下一步！"),
            target_page=completion_resp.get("target_page"),
            action_hint=completion_resp.get("action_hint"),
            estimated_duration=completion_resp.get("estimated_duration", 5),
            api_call=completion_resp.get("api_call"),
            deadline_minutes=completion_resp.get("estimated_duration", 5),
        )

    return _session_to_response(session)


@router.post("/skip", response_model=GuideStateResponse)
async def skip_step(
    body: GuideSkipRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Skip current step."""
    session = await GuideService.get_active_session(db, user.id)
    if not session:
        return GuideStateResponse(
            sessionId="", currentStep="DONE", stepStatus="completed",
            guideMessage="没有进行中的学习引导", completedSteps=0, totalSteps=11,
        )

    from app.services.guide_service import GuideService as GS
    next_step = GS.get_next_step(session.current_step, {})

    await GuideService.update_step(
        db, session, step=next_step, status="in_progress",
        guide_message=f"好的，跳过这一步。{body.reason or ''} 我们进入下一个环节~",
        target_page="NONE",
    )

    return _session_to_response(session)


@router.post("/action", response_model=GuideStateResponse)
async def guide_action(
    body: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Record a user action (goal complete, question asked, note written, etc.)"""
    session = await GuideService.get_active_session(db, user.id)
    if not session:
        return GuideStateResponse(
            sessionId="", currentStep="DONE", stepStatus="completed",
            guideMessage="没有进行中的学习引导", completedSteps=0, totalSteps=11,
        )

    action_type = body.get("actionType", "")
    action_data = body.get("data", {})

    if action_type == "goal_complete":
        await GuideService.record_signal(db, user.id, session.id, "goal_complete", action_data)
    elif action_type == "question":
        await GuideService.record_signal(db, user.id, session.id, "question", action_data)
    elif action_type == "note":
        await GuideService.record_signal(db, user.id, session.id, "note", action_data)
    elif action_type == "assessment_submit":
        await GuideService.record_signal(db, user.id, session.id, "goal_complete", action_data)
    else:
        await GuideService.record_signal(db, user.id, session.id, "interaction", action_data)

    # Re-evaluate completion
    aggregated = await GuideService.aggregate_signals(db, session)
    completion = GuideService.calculate_completion(aggregated, session.current_step)
    session.completion_score = completion
    await db.commit()

    return _session_to_response(session)


@router.post("/remind", response_model=GuideStateResponse)
async def trigger_reminder(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Trigger a reminder for the current step (called by Celery or frontend)."""
    session = await GuideService.get_active_session(db, user.id)
    if not session:
        return GuideStateResponse(
            sessionId="", currentStep="DONE", stepStatus="completed",
            guideMessage="没有进行中的学习引导", completedSteps=0, totalSteps=11,
        )

    elapsed = 0
    if session.step_start_time:
        elapsed = (datetime.utcnow() - session.step_start_time).total_seconds() / 60

    agent = GuideAgent()
    agent_ctx = await build_agent_context(
        {"user_id": str(user.id), "kb_id": str(session.kb_id) if session.kb_id else None}, db
    )
    reminder = await agent.generate_reminder(
        agent_ctx, session.current_step, elapsed, session.reminder_count or 0
    )

    session.reminder_count = (session.reminder_count or 0) + 1
    session.guide_message = reminder.get("guide_message", "还在看吗？")
    await db.commit()
    await db.refresh(session)

    return _session_to_response(session)


@router.get("/timeline")
async def get_timeline(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get today's timeline (steps and schedule)."""
    session = await GuideService.get_active_session(db, user.id)
    steps = GuideService.STEPS
    current_idx = steps.index(session.current_step) if session and session.current_step in steps else 0

    timeline = []
    for i, step in enumerate(steps):
        status = "pending"
        if i < current_idx:
            status = "completed"
        elif i == current_idx:
            status = session.step_status if session else "pending"
        timeline.append({"step": step, "status": status, "index": i})

    return {"timeline": timeline, "currentStepIndex": current_idx}


# ── Helpers ──

def _session_to_response(session: GuidedSession) -> GuideStateResponse:
    deadline = None
    if session.step_deadline:
        deadline = session.step_deadline.isoformat()
    return GuideStateResponse(
        sessionId=str(session.id),
        currentStep=session.current_step,
        stepStatus=session.step_status,
        guideMessage=session.guide_message or "",
        targetPage=session.target_page,
        actionHint=session.action_hint,
        estimatedDuration=session.estimated_duration or 0,
        completionScore=session.completion_score or 0,
        completedSteps=session.completed_steps or 0,
        totalSteps=session.total_steps or 11,
        deadline=deadline,
        reminderCount=session.reminder_count or 0,
        behaviorSignals=session.behavior_signals or {},
        apiCall=session.api_call,
    )
