"""每日任务 API"""
import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.schemas.companion import (
    DailyTaskResponse,
    DailyTaskCompleteRequest,
    CalendarDataResponse,
)

router = APIRouter(prefix="/daily-task", tags=["daily-task"])


@router.get("/today", response_model=DailyTaskResponse | None)
async def get_today_task(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取今日任务（自动同步学习路径完成状态）"""
    from app.services.daily_task_service import DailyTaskService
    task = await DailyTaskService.sync_task_with_learning_path(db, user.id)
    if task is None:
        return None
    total = len(task.node_ids or []) or 1
    completed = len(task.completed_node_ids or [])
    return DailyTaskResponse(
        taskId=str(task.id),
        taskDate=task.task_date.isoformat(),
        taskType=task.task_type,
        nodeIds=task.node_ids or [],
        priorityScores=task.priority_scores or [],
        estimatedMinutes=task.estimated_minutes,
        status=task.status,
        completedNodeIds=task.completed_node_ids or [],
        actualMinutes=task.actual_minutes,
        progressPercent=round(completed / total, 3),
    )


@router.post("/generate", response_model=DailyTaskResponse)
async def generate_daily_task(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """生成今日任务"""
    from app.services.daily_task_service import DailyTaskService
    task = await DailyTaskService.generate_daily_task(db, user.id)
    total = len(task.node_ids or []) or 1
    completed = len(task.completed_node_ids or [])
    return DailyTaskResponse(
        taskId=str(task.id),
        taskDate=task.task_date.isoformat(),
        taskType=task.task_type,
        nodeIds=task.node_ids or [],
        priorityScores=task.priority_scores or [],
        estimatedMinutes=task.estimated_minutes,
        status=task.status,
        completedNodeIds=task.completed_node_ids or [],
        actualMinutes=task.actual_minutes,
        progressPercent=round(completed / total, 3),
    )


@router.post("/{task_id}/start")
async def start_daily_task(
    task_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """开始任务"""
    from app.services.daily_task_service import DailyTaskService
    task = await DailyTaskService.start_task(db, uuid.UUID(task_id))
    return {"success": task is not None}


@router.post("/{task_id}/complete", response_model=DailyTaskResponse)
async def complete_daily_task_node(
    task_id: str,
    body: DailyTaskCompleteRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """完成任务节点"""
    from app.services.daily_task_service import DailyTaskService
    task = await DailyTaskService.complete_node_in_task(
        db, uuid.UUID(task_id), uuid.UUID(body.nodeId), body.actualMinutes,
    )
    total = len(task.node_ids or []) or 1
    completed = len(task.completed_node_ids or [])
    return DailyTaskResponse(
        taskId=str(task.id),
        taskDate=task.task_date.isoformat(),
        taskType=task.task_type,
        nodeIds=task.node_ids or [],
        priorityScores=task.priority_scores or [],
        estimatedMinutes=task.estimated_minutes,
        status=task.status,
        completedNodeIds=task.completed_node_ids or [],
        actualMinutes=task.actual_minutes,
        progressPercent=round(completed / total, 3),
    )


@router.get("/calendar/{year}/{month}", response_model=CalendarDataResponse)
async def get_calendar_data(
    year: int,
    month: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取日历数据"""
    from app.services.daily_task_service import DailyTaskService
    from datetime import date as date_type
    month_date = date_type(year, month, 1)
    calendar = await DailyTaskService.get_calendar_data(db, user.id, month_date)
    return CalendarDataResponse(calendar=calendar)
