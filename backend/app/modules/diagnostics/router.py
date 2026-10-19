"""diagnostics 路由（契约 §2 四端点；前缀由 api_router 统一挂 /api/v1）。"""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.modules.diagnostics import service
from app.modules.diagnostics.schema import CompleteIn, StartIn, TurnIn

router = APIRouter(tags=["diagnostics"])


@router.post("/diagnostics", status_code=201)
async def start_diagnosis(body: StartIn) -> dict:
    return await service.start(body.goal_text)


@router.post("/diagnostics/{session_id}/turns")
async def diagnosis_turn(session_id: str, body: TurnIn) -> StreamingResponse:
    return StreamingResponse(
        service.turn_stream(session_id, body.content),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/diagnostics/{session_id}/complete")
async def complete_diagnosis(session_id: str, body: CompleteIn) -> dict:
    return await service.complete(session_id, body.test_answers)


@router.get("/diagnostics/latest")
async def latest_diagnostic() -> dict:
    return await service.latest()


__all__ = ["router"]
