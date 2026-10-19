"""parse_doc 解析任务（T-032；flows §4，错误 #16）。

三源到 docs 的解析通道（PDF/链接走 job；note 即时 ready 不走 job）：
- payload {doc_id}；重跑幂等：先重置 status=parsing+content='' 再提取（防半截）。
- pdf → filestore.resolve(file_path) → pypdf 提取文本（截断 DOC_CONTENT_MAX_CHARS）。
- link → httpx 抓正文（15s 超时，constitution 二.1），HTML 剥标签取正文（截断同上）。
- 提取成功 → tx 内 status=ready + content；**自动接续 enqueue expand_doc {kb_id}**（flows §4）。
- 空文本/提取失败 → tx 内 status=failed + error_code=DOC_PARSE_FAILED(#16) 后 raise →
  worker 通用退避 1/5/15min 三次 → 终态 failed（last_error 同码名，T-008 口径）。
"""
from __future__ import annotations

import asyncio
import re
from typing import Any

import httpx

from app.config.constants import DOC_CONTENT_MAX_CHARS
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.filestore import resolve
from app.jobs import queue
from app.jobs.types import JobType
from app.jobs.worker import register

_ISO = "%Y-%m-%dT%H:%M:%SZ"
LINK_TIMEOUT_S = 15.0  # 内部 HTTP 15s（constitution 二.1）
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


async def _clip(mark: str) -> str:
    return mark[:DOC_CONTENT_MAX_CHARS]


async def _extract_pdf(rel_path: str) -> str:
    from pypdf import PdfReader

    def _to_text() -> str:
        reader = PdfReader(str(resolve(rel_path)))
        return "\n".join((page.extract_text() or "") for page in reader.pages)

    text = await asyncio.to_thread(_to_text)
    return await _clip(text.strip())


async def _fetch_link_text(rel_url: str) -> str:
    """抓链接正文：15s 超时；失败/状态非 200 都按提取失败（#16）抛出。"""
    text, status = await _fetch_text(rel_url)
    if not text or status != 200:
        raise AppError(ErrorCode.DOC_PARSE_FAILED, details={"stage": "fetch", "http_status": status})
    plain = _TAG.sub(" ", text)
    plain = _WS.sub(" ", plain).strip()
    return await _clip(plain)


async def _fetch_text(rel_url: str) -> tuple[str, int]:
    """真实 HTTP 抓取（测试可 monkeypatch 本函数分流）。"""
    async with httpx.AsyncClient(timeout=LINK_TIMEOUT_S, follow_redirects=True) as client:
        resp = await client.get(rel_url)
        return resp.text, resp.status_code


async def handle(job_id: int, payload: dict[str, Any] | None) -> None:
    payload = payload or {}
    doc_id = int(payload.get("doc_id", 0))  # payload 缺 doc_id → RESOURCE_NOT_FOUND（无半吊执行）
    if not doc_id:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"doc_id": doc_id})
    rows = await db.q(
        "SELECT id, kb_id, type, file_path FROM knowledge_doc "
        "WHERE id = :did AND user_id = :user_id AND deleted_at IS NULL",
        {"did": doc_id},
    )
    if not rows:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"doc_id": doc_id})
    doc = rows[0]

    # job 级幂等重跑：先重置（旧半截产物清除——规则 4 口径）
    await db.execute(
        "UPDATE knowledge_doc SET status = 'parsing', content = '', error_code = NULL "
        "WHERE id = :did AND user_id = :user_id AND deleted_at IS NULL",
        {"did": doc_id},
    )
    try:
        if doc["type"] == "pdf":
            text = await _extract_pdf(doc["file_path"])
        elif doc["type"] == "link":
            text = await _fetch_link_text(doc["file_path"])
        else:
            text = ""
        if not text.strip():
            raise AppError(ErrorCode.DOC_PARSE_FAILED, details={"stage": "empty_text"})
    except AppError:
        await db.execute(
            "UPDATE knowledge_doc SET status = 'failed', error_code = :c "
            "WHERE id = :did AND user_id = :user_id",
            {"c": ErrorCode.DOC_PARSE_FAILED.name, "did": doc_id},
        )
        raise
    except Exception as exc:  # pypdf/network 其他异常 → 同码 failed+退避
        await db.execute(
            "UPDATE knowledge_doc SET status = 'failed', error_code = :c "
            "WHERE id = :did AND user_id = :user_id",
            {"c": ErrorCode.DOC_PARSE_FAILED.name, "did": doc_id},
        )
        raise AppError(
            ErrorCode.DOC_PARSE_FAILED, details={"stage": "extract", "reason": str(exc)[:200]}
        ) from exc

    await db.execute(
        "UPDATE knowledge_doc SET status = 'ready', content = :c "
        "WHERE id = :did AND user_id = :user_id",
        {"c": text, "did": doc_id},
    )
    from app.jobs.tasks.expand_doc import enqueue_expand

    await enqueue_expand(doc["kb_id"])  # 自动接续扩写（flows §4）；命中复用同 expand job


register(JobType.PARSE_DOC.value, handle)

__all__ = ["handle"]
