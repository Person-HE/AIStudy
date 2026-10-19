"""points 路由（T-026 complete / T-041 lesson / T-042 media / T-044 qa；前缀 /api/v1）。"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Query
from fastapi.responses import PlainTextResponse, StreamingResponse

from app.config.constants import QA_QUESTION_MAX
from app.modules.points import qa as points_qa
from app.modules.points import service
from app.modules.points.schema import CompleteIn, CompleteOut, LessonMediaIn, LessonMediaOut

router = APIRouter(tags=["points"])


@router.post("/points/{lp_id}/complete", response_model=CompleteOut)
async def complete_point(lp_id: int, body: Optional[CompleteIn] = None) -> dict:
    seconds = body.study_seconds if body is not None else None
    return await service.complete(lp_id, seconds)


@router.get("/points/{lp_id}/lesson")
async def get_lesson(
    lp_id: int,
    part: Optional[str] = Query(
        default=None,
        description="读原文意图（用户裁定 2026-10-19 方案 B）：仅支持 original——只读取原文文本",
    ),
) -> Any:
    # ?part=original：只读原文分支（pending→404 #20 / ready→plain 文本 / failed→空串），
    # 返回 PlainTextResponse 避免 FastAPI 把 str 再作 JSON 引号包裹（验收 4 plain 文本语义）
    if part == "original":
        text = await service.get_lesson(lp_id, part="original")
        return PlainTextResponse(text, media_type="text/plain")
    return await service.get_lesson(lp_id, part=None)


@router.post(
    "/points/{lp_id}/lesson/media", status_code=202, response_model=LessonMediaOut
)
async def request_lesson_media(lp_id: int, body: LessonMediaIn) -> dict:
    """重试/触发生成（契约 §5；text=gen_text 重试 #44 语义；防抖 202 同 job_id）。"""
    return await service.request_media(lp_id, body.media_type)


@router.get("/points/{lp_id}/qa")
async def qa_stream(
    lp_id: int,
    q: str = Query(max_length=QA_QUESTION_MAX, description="用户问题（≤2000——B17.9）"),
) -> StreamingResponse:
    """答疑 SSE（契约 §5；T-044）：preflight（404 #30 / 复入 409 #48）先于流建立。"""
    ctx = await points_qa.qa_preflight(lp_id)
    return StreamingResponse(
        points_qa.ask_gen(lp_id, q, ctx), media_type="text/event-stream"
    )
