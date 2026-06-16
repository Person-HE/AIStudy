from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

DifficultyLevel = Literal["easy", "medium", "hard"]


class QuizQuestionDTO(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    type: str
    content: str
    options: list[str] | None
    difficulty: int
    errorProneLevel: int
    importanceLevel: int
    timeLimit: int


class QuizGenerateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    documentIds: list[str]
    difficultyLevel: DifficultyLevel = "medium"
    questionCount: int = 5


class QuizSessionResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    sessionId: str
    totalTimeLimit: int
    questions: list[QuizQuestionDTO]


class QuizVerifyRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    sessionId: str = ""
    questionId: str
    userAnswer: list[str]
    questionContent: str = ""
    questionType: str = ""
    options: list[str] | None = None


class QuizVerifyResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    isCorrect: bool
    correctAnswer: list[str]
    explanation: str


class QuizSubmitRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    sessionId: str
    answers: list[dict]


class QuizReportResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    score: int
    summary: str
    correctCount: int
    totalCount: int


class ChatStartRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    mode: str
    documentIds: list[str]
    difficultyLevel: DifficultyLevel = "medium"


class ChatStartResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    sessionId: str
    initialMessage: str
    timeLimitPerTurn: int


class ChatMessageRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    sessionId: str
    message: str
    isTimeout: bool = False


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    reply: str
    suggestEnd: bool


class ChatEndRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    sessionId: str


class ChatReportResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    score: int
    summary: str
    strengths: list[str]
    weaknesses: list[str]
    detailedAnalysis: str
    suggestedReviewNodes: list[str]
