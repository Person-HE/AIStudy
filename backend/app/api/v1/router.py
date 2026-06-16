"""API v1 路由 - 模块化设计"""
from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.user import router as user_router
from app.api.v1.kb import router as kb_router
from app.api.v1.learning_path import router as learning_path_router
from app.api.v1.assessment import router as assessment_router
from app.api.v1.behavior import router as behavior_router
from app.api.v1.companion import router as companion_router
from app.api.v1.guide import router as guide_router

# 新模块化 API
from app.api.v1.srs import router as srs_router
from app.api.v1.study_plan import router as study_plan_router
from app.api.v1.daily_task import router as daily_task_router
from app.api.v1.mastery import router as mastery_router
from app.api.v1.streak import router as streak_router
from app.api.v1.adaptive import router as adaptive_router

api_router = APIRouter(prefix="/api")

# 核心模块
api_router.include_router(auth_router)
api_router.include_router(user_router)
api_router.include_router(kb_router)

# 学习模块
api_router.include_router(learning_path_router)
api_router.include_router(companion_router)

# 新模块化路由
api_router.include_router(srs_router)
api_router.include_router(study_plan_router)
api_router.include_router(daily_task_router)
api_router.include_router(mastery_router)
api_router.include_router(streak_router)
api_router.include_router(adaptive_router)

# 评估和行为模块
api_router.include_router(assessment_router)
api_router.include_router(behavior_router)
api_router.include_router(guide_router)
