"""check 路由（T-051 开检；T-052 turns；T-053 answers；T-054 complete+GET；T-055 abort）。"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse

from app.modules.check import abort, answers, complete, service, turns
from app.modules.check.schema import AnswerIn, CheckStartIn, CompleteIn, TurnIn

router = APIRouter(tags=["check"])


@router.post("/points/{lp_id}/checks")
async def start_check(lp_id: int, body: Optional[CheckStartIn] = None) -> Any:
    """开检（B2.10 单 lp 在路径）：新建 201 / running 模式切换 200 同 check_id。"""
    mode = body.mode if body is not None else None
    result = await service.start_check(lp_id, mode)
    created = result.pop("created")
    return JSONResponse(status_code=201 if created else 200, content=result)


@router.post("/checks/{check_id}/turns")
async def check_turn(check_id: int, body: TurnIn) -> StreamingResponse:
    """对话检追问 SSE（T-052）：预检 404#26/409#27/#50/422#1/409#49 先于流建立。"""
    ctx = await turns.turns_preflight(check_id, body.content)
    return StreamingResponse(turns.turn_gen(ctx, body.content), media_type="text/event-stream")


@router.post("/checks/{check_id}/answers", status_code=201)
async def check_answer(check_id: int, body: AnswerIn) -> dict:
    """客观题/游戏作答（T-053）：服务端比对判定键，201 {check_id, qid, correct, turn_index}。"""
    return await answers.submit_answer(check_id, body.qid, body.answer_index)


@router.post("/checks/{check_id}/complete")
async def complete_check(check_id: int, body: Optional[CompleteIn] = None) -> dict:
    """终局判定（T-054 决策点⑥）：tx 内落信号/迁移 LP；finished 幂等回放 200。"""
    final_answer = body.final_answer if body is not None else None
    return await complete.complete_check(check_id, final_answer)


@router.get("/checks/{check_id}")
async def get_check(check_id: int) -> dict:
    """检查询（T-054 rule 5，B19）：判定记录查询面。"""
    return await complete.get_check(check_id)


@router.post("/checks/{check_id}/abort")
async def abort_check(check_id: int) -> dict:
    """中止（T-055）：同事务 session→aborted + lp 检中→待检（AC-010-2）。"""
    return await abort.abort_check(check_id)
