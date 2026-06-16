from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class PathDocument(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    title: str
    isCompleted: bool


class KBPathResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    pathId: str
    kbId: str
    title: str
    documents: list[PathDocument]


class MicroGoalResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    documentId: str
    title: str
    content: str = ""
    isCompleted: bool
    sortOrder: int = 0


class KnowledgeCardResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    goalId: str
    cardType: str
    title: str
    html: str
    sortOrder: int = 0


class GoalCardsResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    original: list[KnowledgeCardResponse] = []
    ppt: list[KnowledgeCardResponse] = []
    animation: list[KnowledgeCardResponse] = []
    summary: list[KnowledgeCardResponse] = []


class CompleteGoalResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    success: bool
    documentCompleted: bool


class GeneratePathRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    kbId: str = ""


class QARequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    message: str
    history: list[dict] = []


class QAResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    reply: str


class SaveNoteRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    content: str


class SaveNoteResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    success: bool
    noteNodeId: str
    message: str


class PathDocumentResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    nodeId: str
    title: str
    sortOrder: int = 0
    isCompleted: bool


class LearningPathResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    kbId: str
    title: str
    status: str = "active"
    documents: list[PathDocumentResponse]


# ===== 学习计划相关 =====

class DailyPlanItem(BaseModel):
    """每日计划项"""
    model_config = ConfigDict(populate_by_name=True)

    nodeId: str
    nodeTitle: str
    type: str  # "learn" | "review"
    estimatedMinutes: int = 15
    description: str = ""


class DailyPlan(BaseModel):
    """每日计划"""
    model_config = ConfigDict(populate_by_name=True)

    date: str  # YYYY-MM-DD
    dayNumber: int
    totalMinutes: int = 0
    items: list[DailyPlanItem] = []
    summary: str = ""


class StudyPlanResponse(BaseModel):
    """学习计划响应"""
    model_config = ConfigDict(populate_by_name=True)

    id: str
    kbId: str
    title: str
    totalDays: int = 0
    dailyMinutes: int = 30
    startDate: str = ""
    endDate: str = ""
    overallGoal: str = ""
    phases: list[dict] = []
    dailyPlans: list[DailyPlan] = []
    status: str = "active"


class GeneratePlanRequest(BaseModel):
    """生成学习计划请求"""
    model_config = ConfigDict(populate_by_name=True)

    kbId: str
    dailyMinutes: int = 30
    preferredTime: str = "morning"
