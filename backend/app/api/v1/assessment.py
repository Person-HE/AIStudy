import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.assessment import (
    QuizGenerateRequest,
    QuizSessionResponse,
    QuizQuestionDTO,
    QuizVerifyRequest,
    QuizVerifyResponse,
    QuizSubmitRequest,
    QuizReportResponse,
    ChatStartRequest,
    ChatStartResponse,
    ChatMessageRequest,
    ChatMessageResponse,
    ChatEndRequest,
    ChatReportResponse,
)
from app.agents.examiner import ExaminerAgent
from app.agents.shared.context import build_agent_context

router = APIRouter(prefix="/assessment", tags=["assessment"])


@router.post("/quiz/generate", response_model=QuizSessionResponse)
async def generate_quiz(
    body: QuizGenerateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    state = {"user_id": str(user.id)}
    context = await build_agent_context(state, db)
    examiner = ExaminerAgent()
    result = await examiner.execute(
        context,
        task="generate_quiz",
        document_ids=body.documentIds,
        difficulty_level=body.difficultyLevel,
        question_count=body.questionCount,
    )
    questions = []
    for q in result.get("questions", []):
        questions.append(
            QuizQuestionDTO(
                id=q.get("id", str(uuid.uuid4())),
                type=q.get("type", "single_choice"),
                content=q.get("content", ""),
                options=q.get("options"),
                difficulty=q.get("difficulty", 3),
                errorProneLevel=q.get("errorProneLevel", 3),
                importanceLevel=q.get("importanceLevel", 3),
                timeLimit=q.get("timeLimit", 60),
            )
        )
    return QuizSessionResponse(
        sessionId=result.get("sessionId", str(uuid.uuid4())),
        totalTimeLimit=result.get("totalTimeLimit", 300),
        questions=questions,
    )


@router.post("/quiz/verify", response_model=QuizVerifyResponse)
async def verify_quiz_answer(
    body: QuizVerifyRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    state = {"user_id": str(user.id)}
    context = await build_agent_context(state, db)
    examiner = ExaminerAgent()
    result = await examiner.execute(
        context,
        task="verify_answer",
        question_id=body.questionId,
        user_answer=body.userAnswer,
        question_content=body.questionContent,
        question_type=body.questionType,
        options=body.options,
    )
    return QuizVerifyResponse(
        isCorrect=result.get("isCorrect", False),
        correctAnswer=result.get("correctAnswer", []),
        explanation=result.get("explanation", ""),
    )


@router.post("/quiz/submit", response_model=QuizReportResponse)
async def submit_quiz(
    body: QuizSubmitRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    state = {"user_id": str(user.id)}
    context = await build_agent_context(state, db)
    examiner = ExaminerAgent()
    result = await examiner.execute(
        context,
        task="submit_quiz",
        session_id=body.sessionId,
        answers=body.answers,
    )
    return QuizReportResponse(
        score=result.get("score", 0),
        summary=result.get("summary", ""),
        correctCount=result.get("correctCount", 0),
        totalCount=result.get("totalCount", 0),
    )


@router.post("/chat/start", response_model=ChatStartResponse)
async def start_chat(
    body: ChatStartRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    state = {"user_id": str(user.id)}
    context = await build_agent_context(state, db)
    examiner = ExaminerAgent()
    result = await examiner.execute(
        context,
        task="start_chat",
        mode=body.mode,
        document_ids=body.documentIds,
        difficulty_level=body.difficultyLevel,
    )
    return ChatStartResponse(
        sessionId=result.get("sessionId", str(uuid.uuid4())),
        initialMessage=result.get("initialMessage", "Hello! Let's begin."),
        timeLimitPerTurn=result.get("timeLimitPerTurn", 60),
    )


@router.post("/chat/message", response_model=ChatMessageResponse)
async def chat_message(
    body: ChatMessageRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    state = {"user_id": str(user.id)}
    context = await build_agent_context(state, db)
    examiner = ExaminerAgent()
    result = await examiner.execute(
        context,
        task="chat_message",
        session_id=body.sessionId,
        message=body.message,
        is_timeout=body.isTimeout,
    )
    return ChatMessageResponse(
        reply=result.get("reply", ""),
        suggestEnd=result.get("suggestEnd", False),
    )


@router.post("/chat/end", response_model=ChatReportResponse)
async def end_chat(
    body: ChatEndRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    state = {"user_id": str(user.id)}
    context = await build_agent_context(state, db)
    examiner = ExaminerAgent()
    result = await examiner.execute(
        context,
        task="end_chat",
        session_id=body.sessionId,
    )
    return ChatReportResponse(
        score=result.get("score", 0),
        summary=result.get("summary", ""),
        strengths=result.get("strengths", []),
        weaknesses=result.get("weaknesses", []),
        detailedAnalysis=result.get("detailedAnalysis", ""),
        suggestedReviewNodes=result.get("suggestedReviewNodes", []),
    )
