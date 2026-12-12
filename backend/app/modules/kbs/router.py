"""kbs 路由（T-031 建库 CRUD；T-032 三源上传+docs 列表；T-033 expand；契约 §4 六端点）。

POST /kbs/{kb_id}/docs 双形态请求体（任务规则 1~2）：
- multipart/form-data → file 字段（PDF 源）；
- application/json → {type:"note",content} / {type:"link",url}；
- 其余（type 非法/缺字段/未知 content-type）→ 415 #14（仅 PDF/笔记/链接）。
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Query, Request

import app.jobs.tasks.expand_doc as expand_task  # noqa: F401  # 导入即注册任务体
from app.modules.kbs import doc_edit
from app.modules.kbs.doc_edit import DocContentIn, DocContentOut

from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.kbs import service
from app.modules.kbs.schema import (
    DocCreateOut,
    DocItem,
    DocsOut,
    ExpandIn,
    ExpandOut,
    KbCreateIn,
    KbCreateOut,
    KbDeleteIn,
    KbItem,
    KbsOut,
    KpDetailOut,
    LinkDocIn,
    NoteDocIn,
    PointItem,
    PointsOut,
)

_Unsupported = ErrorCode.UNSUPPORTED_FILE_TYPE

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


@router.get("/kbs/{kb_id}/docs/{doc_id}/content", response_model=DocContentOut)
async def get_doc_content(kb_id: int, doc_id: int) -> dict:
    """文档正文读口（编辑器/只读预览共用；version=乐观锁锚）。"""
    return await doc_edit.get_doc_content(kb_id, doc_id)


@router.put("/kbs/{kb_id}/docs/{doc_id}/content", response_model=DocContentOut)
async def update_doc_content(kb_id: int, doc_id: int, body: DocContentIn) -> dict:
    """正文更新（仅 note/ai_generated；乐观锁：版本不符 → 409 #51）。"""
    return await doc_edit.update_doc_content(kb_id, doc_id, body.content, body.expected_version)


@router.post("/kbs/{kb_id}/expand", status_code=202, response_model=ExpandOut)
async def expand_kb(kb_id: int, body: ExpandIn) -> dict:
    """库级 AI 扩写（T-033）：同库 pending/running → 409 #47；202 {job_id}。"""
    await service.assert_kb_readable(kb_id)
    job_id, existed = await expand_task.enqueue_expand(kb_id)
    if existed:
        raise AppError(ErrorCode.EXPAND_IN_PROGRESS, details={"kb_id": kb_id, "job_id": job_id})
    return {"job_id": job_id}


@router.get("/kbs/{kb_id}/points", response_model=PointsOut)
async def list_points(
    kb_id: int, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)
) -> dict:
    """知识点列表（T-034；B17.1 limit 默认 50；软删过滤+order_index 排序）。"""
    return {"items": await service.list_points(kb_id, limit, offset)}


@router.get("/kbs/{kb_id}/points/{kp_id}", response_model=KpDetailOut)
async def get_kp_detail(kb_id: int, kp_id: int) -> dict:
    """kp 详情 + lp 摘要（T-034 规则 2；跨库/软删 → 404 #2）。"""
    return await service.get_kp_detail(kb_id, kp_id)
