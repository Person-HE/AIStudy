"""伴学核心 API"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import json

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.models.behavior import CompanionSession, BehaviorLog
from app.schemas.companion import (
    CompanionStartRequest,
    CompanionStateResponse,
    CompanionStatus,
    CompanionAdvanceRequest,
    CompanionActionRequest,
    GapFillRequest,
    GapFillResponse,
    ReviewNoteRequest,
    ReviewNoteResponse,
    SummarizeRequest,
    SummarizeResponse,
    DailyPlanRequest,
    DailyPlanResponse,
    BehaviorLogRequest,
    SettlementResponse,
)
from app.agents.orchestrator import Orchestrator
from app.agents.shared.context import build_agent_context
from app.agents.planner import PlannerAgent
from app.agents.healer import HealerAgent
from app.agents.reviewer import ReviewerAgent
from app.agents.companion import CompanionAgent

router = APIRouter(prefix="/companion", tags=["companion"])


def _state_to_response(state: dict, session: CompanionSession) -> CompanionStateResponse:
    """将状态转换为响应"""
    return CompanionStateResponse(
        sessionId=str(session.id),
        userId=str(session.user_id),
        kbId=str(session.kb_id),
        status=CompanionStatus(state.get("status", "PLANNING")),
        currentFocus=state.get("current_focus", ""),
        disciplineScore=state.get("discipline_score", 100),
        lastFeedback=state.get("last_feedback", ""),
        assessmentScore=state.get("assessment_score"),
        learningSummary=state.get("learning_summary"),
        noteReview=state.get("note_review"),
        gapNodes=state.get("gap_nodes"),
        learningCards=state.get("learning_cards"),
        masteryLevel=state.get("mastery_level"),
        nextReviewDate=state.get("next_review_date"),
    )


# ===== 伴学核心 API =====

@router.post("/start", response_model=CompanionStateResponse)
async def start_companion(
    body: CompanionStartRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """启动伴学：优先恢复未完成会话"""
    # 1. 检查是否有未完成会话
    active_result = await db.execute(
        select(CompanionSession).where(
            CompanionSession.user_id == user.id,
            CompanionSession.status != "DONE",
        ).order_by(CompanionSession.created_at.desc()).limit(1)
    )
    active_session = active_result.scalar_one_or_none()

    if active_session and active_session.state_data:
        state = dict(active_session.state_data)
        idle_hours = 0
        if active_session.updated_at:
            idle_hours = (datetime.utcnow() - active_session.updated_at).total_seconds() / 3600
        if idle_hours > 72:
            state["resumed_after_break"] = True
            state["idle_hours"] = idle_hours
        state.pop("_db", None)
        active_session.state_data = state
        await db.commit()
        await db.refresh(active_session)
        return _state_to_response(state, active_session)

    # 2. 新建会话
    kb_id = uuid.uuid4()
    if body.kbId:
        try:
            kb_id = uuid.UUID(body.kbId)
        except (ValueError, AttributeError):
            pass

    session = CompanionSession(
        user_id=user.id,
        kb_id=kb_id,
        status="PLANNING",
        state_data={},
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)

    state: dict = {
        "user_id": str(user.id),
        "kb_id": str(session.kb_id),
        "status": CompanionStatus.PLANNING,
        "discipline_score": 100,
        "current_focus": "",
        "last_feedback": "",
        "combo_count": 0,
        "gap_fill_count": 0,
        "note_review_count": 0,
        "time_spent": 0,
        "_db": db,
    }

    orchestrator = Orchestrator()
    state = await orchestrator.run_step(state)

    state.pop("_db", None)
    session.state_data = state
    session.status = state.get("status", "PLANNING")
    await db.commit()
    await db.refresh(session)

    return _state_to_response(state, session)


@router.get("/state", response_model=CompanionStateResponse)
async def get_companion_state(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取伴学状态"""
    result = await db.execute(
        select(CompanionSession)
        .where(CompanionSession.user_id == user.id)
        .order_by(CompanionSession.created_at.desc())
        .limit(1)
    )
    session = result.scalar_one_or_none()
    if session is None:
        return CompanionStateResponse(
            sessionId="",
            userId=str(user.id),
            kbId="",
            status=CompanionStatus.PLANNING,
            currentFocus="",
            disciplineScore=100,
            lastFeedback="",
        )
    state = session.state_data or {}
    return _state_to_response(state, session)


@router.post("/advance", response_model=CompanionStateResponse)
async def advance_companion(
    body: CompanionAdvanceRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """推进伴学流程"""
    result = await db.execute(
        select(CompanionSession)
        .where(CompanionSession.user_id == user.id)
        .order_by(CompanionSession.created_at.desc())
        .limit(1)
    )
    session = result.scalar_one_or_none()
    if session is None:
        return CompanionStateResponse(
            sessionId="",
            userId=str(user.id),
            kbId="",
            status=CompanionStatus.PLANNING,
            currentFocus="",
            disciplineScore=100,
            lastFeedback="",
        )

    state = session.state_data or {}
    state["_db"] = db

    orchestrator = Orchestrator()
    state = await orchestrator.advance(state)
    state = await orchestrator.run_step(state)

    state.pop("_db", None)
    session.state_data = state
    session.status = state.get("status", "PLANNING")
    await db.commit()
    await db.refresh(session)

    return _state_to_response(state, session)


@router.post("/action")
async def companion_action(
    body: CompanionActionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """执行伴学动作"""
    result = await db.execute(
        select(CompanionSession)
        .where(CompanionSession.user_id == user.id)
        .order_by(CompanionSession.created_at.desc())
        .limit(1)
    )
    session = result.scalar_one_or_none()
    if session is None:
        return {"success": False, "state": None}

    state = session.state_data or {}
    payload = body.payload or {}

    if body.actionType == "submit_answer":
        state["assessment_score"] = payload.get("score", 0)
        state["assessment_mode"] = payload.get("mode", "quiz")
    elif body.actionType == "save_note":
        state["user_note"] = payload.get("content", "")
    elif body.actionType == "complete_learning":
        state["learning_done"] = True
        state["time_spent"] = payload.get("time_spent", 0)
    elif body.actionType == "update_focus":
        state["current_node_id"] = payload.get("nodeId", state.get("current_node_id"))
        state["current_focus"] = payload.get("title", state.get("current_focus", ""))

    session.state_data = state
    await db.commit()
    await db.refresh(session)

    return {"success": True, "state": _state_to_response(state, session)}


@router.post("/settlement", response_model=SettlementResponse)
async def settlement(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """手动触发会话结算"""
    result = await db.execute(
        select(CompanionSession)
        .where(CompanionSession.user_id == user.id)
        .order_by(CompanionSession.created_at.desc())
        .limit(1)
    )
    session = result.scalar_one_or_none()
    if session is None:
        return SettlementResponse(success=False, message="No active session")

    state = session.state_data or {}
    state["_db"] = db

    orchestrator = Orchestrator()
    state = await orchestrator._settlement_node(state)

    state.pop("_db", None)
    session.state_data = state
    session.status = "DONE"
    await db.commit()

    return SettlementResponse(
        success=True,
        masteryLevel=state.get("mastery_level"),
        nextReviewDate=state.get("next_review_date"),
        nodeStatus=state.get("node_status"),
        streakUpdated=state.get("streak_updated", False),
        message="Settlement completed successfully",
    )


# ===== 伴学辅助 API =====

@router.post("/plan", response_model=DailyPlanResponse)
async def create_daily_plan(
    body: DailyPlanRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """生成每日学习计划"""
    state = {"user_id": str(user.id), "kb_id": body.kbId}
    context = await build_agent_context(state, db)
    planner = PlannerAgent()
    result = await planner.execute(context, task="daily_plan", kb_id=body.kbId)
    nodes = result.get("nodesToLearn", [])
    return DailyPlanResponse(
        message=result.get("message", ""),
        nodesToLearn=[n.get("nodeId", n.get("id", "")) for n in nodes],
        estimatedMinutes=sum(n.get("estimatedMinutes", 15) for n in nodes),
    )


@router.post("/gap-fill", response_model=GapFillResponse)
async def gap_fill(
    body: GapFillRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """查漏补缺"""
    state = {"user_id": str(user.id), "kb_id": ""}
    context = await build_agent_context(state, db)
    healer = HealerAgent()
    result = await healer.execute(context, assessment_results=body.assessmentResults)
    return GapFillResponse(gapNodes=result.get("gap_nodes", []))


@router.post("/summarize", response_model=SummarizeResponse)
async def summarize(
    body: SummarizeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """总结学习历程"""
    state = {"user_id": str(user.id), "kb_id": body.kbId}
    context = await build_agent_context(state, db)
    reviewer = ReviewerAgent()
    result = await reviewer.execute(context, task="summarize", kb_id=body.kbId)
    return SummarizeResponse(summary=result.get("summary", ""))


@router.post("/review-note", response_model=ReviewNoteResponse)
async def review_note(
    body: ReviewNoteRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """评审用户笔记"""
    state = {"user_id": str(user.id), "kb_id": "", "current_node_id": body.nodeId}
    context = await build_agent_context(state, db)
    reviewer = ReviewerAgent()
    result = await reviewer.execute(
        context,
        task="review_note",
        note_content=body.noteContent,
        node_content="",
    )
    return ReviewNoteResponse(
        isAdequate=result.get("isAdequate", True),
        feedback=result.get("feedback", ""),
    )


# ===== WebSocket API =====

@router.websocket("/ws")
async def companion_ws(
    websocket: WebSocket,
    user_id: str = "",
):
    """伴学 WebSocket"""
    await websocket.accept()

    from app.models.base import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        try:
            result = await db.execute(
                select(CompanionSession)
                .where(CompanionSession.user_id == user_id if user_id else True)
                .order_by(CompanionSession.created_at.desc())
                .limit(1)
            )
            session = result.scalar_one_or_none()
            if session and session.state_data:
                await websocket.send_json(session.state_data)
            else:
                await websocket.send_json({"status": "PLANNING", "message": "No active session"})

            while True:
                data = await websocket.receive_text()
                parsed = json.loads(data)
                log_request = BehaviorLogRequest(**parsed)

                from app.models.behavior import BehaviorLog
                log = BehaviorLog(
                    user_id=user_id if user_id else uuid.uuid4(),
                    action_type=log_request.actionType,
                    metadata_=log_request.metadata,
                )
                db.add(log)
                await db.commit()

                state = {"user_id": user_id}
                if session and session.state_data:
                    state = dict(session.state_data)
                state["_db"] = db

                context = await build_agent_context(state, db)
                companion = CompanionAgent()
                feedback = await companion.execute(
                    context,
                    action_type=log_request.actionType,
                    combo=state.get("combo_count", 0),
                )

                state.pop("_db", None)
                if session:
                    session.state_data = state
                    await db.commit()

                await websocket.send_json(feedback)

        except WebSocketDisconnect:
            pass
