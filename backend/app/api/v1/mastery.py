"""掌握度 API"""
import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.schemas.companion import (
    MasteryResponse,
    KBMasteryOverviewResponse,
)

router = APIRouter(prefix="/mastery", tags=["mastery"])


@router.get("/{node_id}", response_model=MasteryResponse)
async def get_mastery(
    node_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取节点掌握度"""
    from app.services.mastery_service import MasteryModel
    result = await MasteryModel.calculate_mastery(db, user.id, uuid.UUID(node_id))
    return MasteryResponse(**result)


@router.get("/kb/{kb_id}/overview", response_model=KBMasteryOverviewResponse)
async def get_kb_mastery_overview(
    kb_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取知识库掌握度总览"""
    from app.services.mastery_service import MasteryModel
    result = await MasteryModel.get_kb_overview(db, user.id, uuid.UUID(kb_id))
    return KBMasteryOverviewResponse(**result)
