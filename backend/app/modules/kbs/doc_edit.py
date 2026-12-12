"""文档正文编辑面（2026-12-04 需求②）：GET/PUT /kbs/{kb_id}/docs/{doc_id}/content。

- GET：返回正文 + title/type/status + version（=COALESCE(updated_at, created_at)，
  乐观锁锚）；content 可为 null（PDF 提取中文本缺失等）。
- PUT：仅可编辑类型（note/ai_generated）；体 {content(1..200_000), expected_version}
  ——版本比对 tx 写（content+updated_at）；版本不符 → 409 #51 DOC_CONTENT_CONFLICT
  （外部已改动，前端提示重载）；软删/跨库 → 404 #2；类型不可编辑 → 400 #8。
- 副作用登记：PUT 为显式写端点（interaction-spec §5）；不触发派生（知识点不重建——
  编辑正文不改已抽取知识点，重新抽取为后续需求）。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

_ISO = "%Y-%m-%dT%H:%M:%SZ"
_EDITABLE_TYPES = ("note", "ai_generated")

_DOC_SELECT = (
    "SELECT id, kb_id, type, title, content, status, "
    "COALESCE(updated_at, created_at) AS version "
    "FROM knowledge_doc WHERE id = :doc_id AND kb_id = :kb_id AND user_id = :user_id "
    "AND deleted_at IS NULL"
)


class DocContentOut(BaseModel):
    """GET 正文响应：content 可空（只读预览空态由前端承担）。"""

    doc_id: int
    kb_id: int
    type: str
    title: str
    status: str
    content: Optional[str] = None
    version: str


class DocContentIn(BaseModel):
    """PUT 体：content 长度闸（防失控粘贴；notes 常规体量 <200k 字符）。"""

    content: str = Field(min_length=1, max_length=200_000)
    expected_version: str = Field(min_length=1, max_length=32)


async def get_doc_content(kb_id: int, doc_id: int) -> dict[str, Any]:
    row = await db.q_one(_DOC_SELECT, {"kb_id": kb_id, "doc_id": doc_id})
    if row is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"doc_id": doc_id})
    return DocContentOut(
        doc_id=int(row["id"]),
        kb_id=int(row["kb_id"]),
        type=str(row["type"]),
        title=str(row["title"]),
        status=str(row["status"]),
        content=row["content"],
        version=str(row["version"]),
    ).model_dump()


async def update_doc_content(kb_id: int, doc_id: int, content: str, expected_version: str) -> dict[str, Any]:
    row = await db.q_one(_DOC_SELECT, {"kb_id": kb_id, "doc_id": doc_id})
    if row is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"doc_id": doc_id})
    if str(row["type"]) not in _EDITABLE_TYPES:
        raise AppError(
            ErrorCode.UNSUPPORTED_FILE_TYPE,
            details={"doc_id": doc_id, "type": row["type"], "editable": list(_EDITABLE_TYPES)},
        )
    now = datetime.now(timezone.utc).strftime(_ISO)
    async with db.tx():
        cur = await db.execute(
            "UPDATE knowledge_doc SET content = :c, updated_at = :now "
            "WHERE id = :doc_id AND kb_id = :kb_id AND user_id = :user_id "
            "AND deleted_at IS NULL AND COALESCE(updated_at, created_at) = :ver",
            {"c": content, "now": now, "kb_id": kb_id, "doc_id": doc_id, "ver": expected_version},
        )
        if cur.rowcount != 1:  # 版本不符：外部已改动（乐观锁冲突）
            raise AppError(
                ErrorCode.DOC_CONTENT_CONFLICT,
                details={"doc_id": doc_id, "expected_version": expected_version},
            )
    return DocContentOut(
        doc_id=int(row["id"]),
        kb_id=int(row["kb_id"]),
        type=str(row["type"]),
        title=str(row["title"]),
        status=str(row["status"]),
        content=content,
        version=now,
    ).model_dump()
