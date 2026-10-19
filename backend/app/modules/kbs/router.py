"""kbs 路由（T-031 建库 CRUD；T-032 三源上传 + docs 列表；契�?§4 五端点）�?
POST /kbs/{kb_id}/docs 双形态请求体（任务规�?1~2）：
- multipart/form-data �?file 字段（PDF 源）�?- application/json �?{type:"note",content} / {type:"link",url}�?- 其余（type 非法/缺字段）�?415 #14（仅 PDF/笔记/链接）�?"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Request

from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.kbs import service

_Unsupported = ErrorCode.UNSUPPORTED_FILE_TYPE
from app.modules.kbs.schema import (
    DocCreateOut,
    DocItem,
    DocsOut,
    KbCreateIn,
    KbCreateOut,
    KbDeleteIn,
    KbItem,
    KbsOut,
    LinkDocIn,
    NoteDocIn,
)

router = APIRouter(tags=["kbs"])


@router.post("/kbs", status_code=201, response_model=KbCreateOut)
async def create_kb(body: KbCreateIn) -> dict:
    return await service.create_kb(body.name, body.description)


@router.get("/kbs", response_model=KbsOut, response_model_exclude_none=True)
async def list_kbs() -> dict:
    return {"items": await service.list_kbs()}


@router.delete("/kbs/{kb_id}", status_code=204)
async def delete_kb(kb_id: int, body: Optional[KbDeleteIn] = None) -> None:
    # body 缺失与 confirm 非 true 同归 #39（危险删除消耗一次显式确认）
    await service.delete_kb(kb_id, bool(body and body.confirm))


@router.post("/kbs/{kb_id}/docs", status_code=202, response_model=DocCreateOut)
async def create_doc(kb_id: int, request: Request) -> dict:
    """三源上传（T-032）：multipart=PDF；JSON=note/link；202 {doc_id, job_id}。"""
    ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if ctype == "multipart/form-data":
        from app.core.filestore import parse_multipart_file

        body = await request.body()
        try:
            filename, data = parse_multipart_file(request.headers["content-type"], body)
        except ValueError as exc:
            raise AppError(_Unsupported, details={"stage": "multipart", "reason": str(exc)}) from exc
        return await service.create_pdf_doc(kb_id, data, filename)
    if ctype == "application/json":
        raw = await request.json()
        if not isinstance(raw, dict):
            raise AppError(_Unsupported, details={"stage": "body", "reason": "JSON body 必须是对象"})
        ttype = raw.get("type")
        if ttype == "note":
            parsed = NoteDocIn.model_validate(raw)
            return await service.create_note_doc(kb_id, parsed.content)
        if ttype == "link":
            parsed = LinkDocIn.model_validate(raw)
            return await service.create_link_doc(kb_id, parsed.url)
        raise AppError(_Unsupported, details={"stage": "type", "got": str(ttype)})
    raise AppError(_Unsupported, details={"stage": "content_type", "got": ctype})


@router.get("/kbs/{kb_id}/docs", response_model=DocsOut, response_model_exclude_none=True)
async def list_docs(kb_id: int) -> dict:
    return {"items": await service.list_docs(kb_id)}
