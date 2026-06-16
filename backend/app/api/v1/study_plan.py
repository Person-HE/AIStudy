"""学习计划 API"""
import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.schemas.companion import (
    StudyPlanCreateRequest,
    StudyPlanResponse,
)

router = APIRouter(prefix="/plan", tags=["study-plan"])


@router.post("/create", response_model=StudyPlanResponse)
async def create_study_plan(
    body: StudyPlanCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """创建学习计划"""
    from app.services.daily_task_service import StudyPlanService
    plan = await StudyPlanService.create_plan(
        db, user.id, uuid.UUID(body.kbId), body.title, body.estimatedDays,
    )
    total = plan.total_nodes or 1
    return StudyPlanResponse(
        planId=str(plan.id),
        kbId=str(plan.kb_id),
        title=plan.title,
        totalNodes=plan.total_nodes,
        completedNodes=plan.completed_nodes,
        masteredNodes=plan.mastered_nodes,
        currentPhase=plan.current_phase,
        status=plan.status,
        estimatedDays=plan.estimated_days,
        startDate=plan.start_date.isoformat() if plan.start_date else None,
        targetEndDate=plan.target_end_date.isoformat() if plan.target_end_date else None,
        progressPercent=round(plan.completed_nodes / total, 3),
    )


@router.get("/active", response_model=StudyPlanResponse | None)
async def get_active_plan(
    kbId: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取活跃计划"""
    from app.services.daily_task_service import StudyPlanService
    kb_uuid = uuid.UUID(kbId) if kbId else None
    plan = await StudyPlanService.get_active_plan(db, user.id, kb_uuid)
    if plan is None:
        return None
    total = plan.total_nodes or 1
    return StudyPlanResponse(
        planId=str(plan.id),
        kbId=str(plan.kb_id),
        title=plan.title,
        totalNodes=plan.total_nodes,
        completedNodes=plan.completed_nodes,
        masteredNodes=plan.mastered_nodes,
        currentPhase=plan.current_phase,
        status=plan.status,
        estimatedDays=plan.estimated_days,
        startDate=plan.start_date.isoformat() if plan.start_date else None,
        targetEndDate=plan.target_end_date.isoformat() if plan.target_end_date else None,
        progressPercent=round(plan.completed_nodes / total, 3),
    )


@router.post("/{plan_id}/pause")
async def pause_plan(
    plan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """暂停计划"""
    from app.models.study import StudyPlan
    result = await db.execute(select(StudyPlan).where(StudyPlan.id == uuid.UUID(plan_id)))
    plan = result.scalar_one_or_none()
    if plan:
        plan.status = "paused"
        await db.commit()
    return {"success": plan is not None}


@router.post("/{plan_id}/resume")
async def resume_plan(
    plan_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """恢复计划"""
    from app.models.study import StudyPlan
    result = await db.execute(select(StudyPlan).where(StudyPlan.id == uuid.UUID(plan_id)))
    plan = result.scalar_one_or_none()
    if plan:
        plan.status = "active"
        await db.commit()
    return {"success": plan is not None}
