from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict


class CompanionStatus(str, Enum):
    PLANNING = "PLANNING"
    LEARNING = "LEARNING"
    ASSESSING = "ASSESSING"
    GAP_FILLING = "GAP_FILLING"
    SUMMARY = "SUMMARY"
    NOTE_CREATION = "NOTE_CREATION"
    NOTE_REVIEW = "NOTE_REVIEW"
    SETTLEMENT = "SETTLEMENT"
    DONE = "DONE"


class CompanionStartRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    kbId: str


class CompanionStateResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    sessionId: str
    userId: str
    kbId: str
    status: CompanionStatus
    currentFocus: str
    disciplineScore: int
    lastFeedback: str
    # 新增字段
    assessmentScore: float | None = None
    learningSummary: str | None = None
    noteReview: dict | None = None
    gapNodes: list | None = None
    learningCards: list | None = None
    masteryLevel: float | None = None
    nextReviewDate: str | None = None


class CompanionAdvanceRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    action: str | None = None


class CompanionActionRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    actionType: str
    payload: dict | None = None


class GapFillRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    assessmentResults: dict


class GapFillResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    gapNodes: list[dict]


class ReviewNoteRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    noteContent: str
    nodeId: str


class ReviewNoteResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    isAdequate: bool
    feedback: str


class SummarizeRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    kbId: str


class SummarizeResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    summary: str


class DailyPlanRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    kbId: str


class DailyPlanResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    message: str
    nodesToLearn: list[str]
    estimatedMinutes: int = 0


class BehaviorLogRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    actionType: str
    metadata: dict = {}


# ===== 新增 Schemas =====

class ReviewSubmitRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    nodeId: str
    quality: int  # 0-5 SM-2 quality
    assessmentScore: float | None = None
    assessmentMode: str = "quiz"


class ReviewSubmitResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    nextReviewDate: str
    interval: int
    easeFactor: float
    masteryLevel: float
    retentionRate: float
    status: str


class DueReviewsResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    reviews: list[dict]
    totalCount: int


class ForecastResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    forecast: list[dict]


class StudyPlanCreateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    kbId: str
    title: str
    estimatedDays: int = 14


class StudyPlanResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    planId: str
    kbId: str
    title: str
    totalNodes: int
    completedNodes: int
    masteredNodes: int
    currentPhase: str
    status: str
    estimatedDays: int
    startDate: str | None = None
    targetEndDate: str | None = None
    progressPercent: float = 0.0


class DailyTaskResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    taskId: str
    taskDate: str
    taskType: str
    nodeIds: list[str]
    priorityScores: list[float]
    estimatedMinutes: int
    status: str
    completedNodeIds: list[str]
    actualMinutes: int
    progressPercent: float = 0.0


class DailyTaskCompleteRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    nodeId: str
    actualMinutes: int = 0


class CalendarDataResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    calendar: list[dict]


class MasteryResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    nodeId: str
    overall: float
    dimensions: dict
    level: str
    nextAction: dict


class KBMasteryOverviewResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    kbId: str
    totalNodes: int
    statusDistribution: dict
    masteredRate: float
    learningRate: float


class AdaptiveFeedbackRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    context: dict  # {consecutive_wrong, idle_minutes, speed_ratio, score_delta, ...}


class AdaptiveFeedbackResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    actions: list[dict]
    hasAdjustment: bool


class AdaptiveEventAcceptRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    accepted: bool
    outcomeScore: float | None = None


class StreakResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    currentStreak: int
    longestStreak: int
    totalStudyDays: int
    weeklyGoal: int
    weeklyProgress: int
    lastStudyDate: str | None = None


class SettlementResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    success: bool
    masteryLevel: float | None = None
    nextReviewDate: str | None = None
    nodeStatus: str | None = None
    streakUpdated: bool = False
    message: str = ""
