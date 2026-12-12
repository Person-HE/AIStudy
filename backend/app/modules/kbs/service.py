"""kbs 服务（T-031 建库 CRUD + T-032 三源上传）。

映射表（03-knowledge-domain.md T-031/T-032 业务规则→实现位置）：
- T-031 规则 1 POST /kbs → create_kb()：quota=20→#46 先判、同名未软删→409 #12、201 三字段；
  无 goal_id 参数（契约无此字段，目标库由 T-023 建）。
- T-031 规则 2 GET /kbs → list_kbs()：{kb_id,name,description?,doc_count,point_count}
  未软删统计（纵向子查询）。
- T-031 规则 3 DELETE /kbs/{id} → delete_kb()：confirm 缺失/非 true→400 #39；#13 未找到；
  同 tx 内 cascade_soft_delete_kb 四层软删（kb→lp→doc→kp，幂等）。
- T-031 规则 4 无 GET /kbs/{kb_id} 详情端点（契约 §4 未列）。
- T-031 规则 5 错误汇总：#13/#12/#46/#39。
- T-032 规则 1/2 POST /kbs/{kb_id}/docs 三源 → create_pdf_doc()/create_note_doc()/
  create_link_doc()：仅 PDF（扩展名+魔数双验→415 #14；>20MB→413 #15）；note 即时
  status=ready（无解析 job，job_id=0=「即时完成态」口径登记）；link type=link+file_path=url；
  三源均 202 {doc_id, job_id}（note 0）。
- T-032 规则 3 parse_doc job 体在 app/jobs/tasks/parse_doc.py（本文件只入队）。
- T-032 规则 4 进度经 GET /jobs/{job_id}（T-008 实现，无自造端点；重试=再 POST docs 重建）。
- T-032 规则 5 GET /kbs/{kb_id}/docs → list_docs() {doc_id,type,title,status,error_code?}。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.config.constants import KB_ACTIVE_QUOTA, PDF_MAX_BYTES
from app.core import db
from app.core.cascade import cascade_soft_delete_kb
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.filestore import save_upload, sanitize_title
from app.jobs import queue
from app.jobs.types import JobType

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


async def _kb_or_404(kb_id: int) -> dict[str, Any]:
    row = await db.q_one(
        "SELECT id FROM knowledge_base WHERE id = :kid AND user_id = :user_id AND deleted_at IS NULL",
        {"kid": kb_id},
    )
    if row is None:
        raise AppError(ErrorCode.KB_NOT_FOUND, details={"kb_id": kb_id})
    return row


async def create_kb(name: str, description: str | None) -> dict[str, Any]:
    async with db.tx():
        count = await db.scalar(
            "SELECT COUNT(*) FROM knowledge_base WHERE user_id = :user_id AND deleted_at IS NULL",
            {},
        )
        if count >= KB_ACTIVE_QUOTA:
            raise AppError(ErrorCode.KB_LIMIT, details={"quota": KB_ACTIVE_QUOTA})
        dup = await db.q_one(
            "SELECT id FROM knowledge_base WHERE user_id = :user_id AND name = :n AND deleted_at IS NULL",
            {"n": name},
        )
        if dup is not None:
            raise AppError(ErrorCode.KB_NAME_EXISTS, details={"name": name})
        row = await db.q_one(
            "INSERT INTO knowledge_base (user_id, name, description, created_at) "
            "VALUES (:user_id, :n, :d, :now) RETURNING id, created_at",
            {"n": name, "d": description, "now": _utc_now()},
        )
    return {"kb_id": row["id"], "name": name, "created_at": row["created_at"]}


async def list_kbs() -> list[dict[str, Any]]:
    rows = await db.q(
        "SELECT kb.id AS kb_id, kb.name, kb.description, "
        "(SELECT COUNT(*) FROM knowledge_doc d WHERE d.kb_id = kb.id AND d.deleted_at IS NULL) AS doc_count, "
        "(SELECT COUNT(*) FROM knowledge_point p WHERE p.kb_id = kb.id AND p.deleted_at IS NULL) AS point_count "
        "FROM knowledge_base kb "
        "WHERE kb.user_id = :user_id AND kb.deleted_at IS NULL ORDER BY kb.id",
        {},
    )
    return [dict(r) for r in rows]


async def assert_kb_readable(kb_id: int) -> None:
    """供 router 校验库存在（#13）；T-033 expand 入口使用。"""
    await _kb_or_404(kb_id)


async def delete_kb(kb_id: int, confirmed: bool) -> None:
    """危险删除类（constitution 二.10）：confirm 缺失/非 true→#39；软删级联同 tx。"""
    if not confirmed:
        raise AppError(ErrorCode.CONFIRM_REQUIRED, details={"kb_id": kb_id})
    row = await db.q_one(
        "SELECT id FROM knowledge_base WHERE id = :kid AND user_id = :user_id AND deleted_at IS NULL",
        {"kid": kb_id},
    )
    if row is None:
        raise AppError(ErrorCode.KB_NOT_FOUND, details={"kb_id": kb_id})
    async with db.tx():
        await cascade_soft_delete_kb(kb_id)


# --------------------------------------------------------------------------- #
# T-032：三源上传与 docs 列表
# --------------------------------------------------------------------------- #
async def _enqueue_parse(doc_id: int) -> int:
    return await queue.enqueue(JobType.PARSE_DOC.value, {"doc_id": doc_id})


async def create_pdf_doc(kb_id: int, data: bytes, original_name: str) -> dict[str, Any]:
    """PDF 源：扩展名+魔数双验（415 #14）、>20MB（413 #15）→ 落地+enqueue parse_doc。"""
    await _kb_or_404(kb_id)
    if len(data) > PDF_MAX_BYTES:
        raise AppError(ErrorCode.FILE_TOO_LARGE, details={"max_bytes": PDF_MAX_BYTES})
    name = sanitize_title(original_name)
    if not name.lower().endswith(".pdf"):
        raise AppError(ErrorCode.UNSUPPORTED_FILE_TYPE, details={"stage": "ext", "filename": name})
    if not data.startswith(b"%PDF-"):
        raise AppError(ErrorCode.UNSUPPORTED_FILE_TYPE, details={"stage": "magic", "title": name})
    if db.LOCAL_USER_ID is None:
        raise RuntimeError("LOCAL_USER_ID 未初始化（T-005 首访建号应在请求前完成）")
    rel_path = save_upload(db.LOCAL_USER_ID, data, ".pdf")
    async with db.tx():
        row = await db.q_one(
            "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, file_path, status, created_at) "
            "VALUES (:user_id, :kb, 'pdf', :t, '', :fp, 'parsing', :now) RETURNING id",
            {"kb": kb_id, "t": name, "fp": rel_path, "now": _utc_now()},
        )
        job_id = await _enqueue_parse(row["id"])
    return {"doc_id": row["id"], "job_id": job_id}


async def create_note_doc(kb_id: int, content: str) -> dict[str, Any]:
    """笔记源：即时可用（不走 parse job，content 直接入库 status=ready）。

    note 无解析 job，但"即时 ready"即解析完成态——按 flows §4 在 tx 外自动接续
    enqueue_expand（enqueue_expand 自带事务防重，禁止嵌套使用，故放 tx 提交后）。
    返回体契约不变：job_id=0 指"无解析 job"登记口径；expand job 由前端经
    409 #47 details.job_id 或失败重试路径感知。
    """
    await _kb_or_404(kb_id)
    async with db.tx():
        row = await db.q_one(
            "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
            "VALUES (:user_id, :kb, 'note', :t, :c, 'ready', :now) RETURNING id",
            {"kb": kb_id, "t": "粘贴笔记", "c": content, "now": _utc_now()},
        )
    from app.jobs.tasks.expand_doc import enqueue_expand

    await enqueue_expand(kb_id)  # 自动接续扩写；命中复用同 expand job（不抛 409）
    return {"doc_id": row["id"], "job_id": 0}  # 登记：契约「job_id 可为即时完成态」=0（无 job 行）


async def create_link_doc(kb_id: int, url: str) -> dict[str, Any]:
    """链接源：type=link、file_path=url、title=host（抓取正文走 parse job）。"""
    await _kb_or_404(kb_id)
    host = url.split("//")[-1].split("/")[0] or "链接"
    async with db.tx():
        row = await db.q_one(
            "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, file_path, status, created_at) "
            "VALUES (:user_id, :kb, 'link', :t, NULL, :u, 'parsing', :now) RETURNING id",
            {"kb": kb_id, "t": host, "u": url, "now": _utc_now()},
        )
        job_id = await _enqueue_parse(row["id"])
    return {"doc_id": row["id"], "job_id": job_id}


async def list_docs(kb_id: int) -> list[dict[str, Any]]:
    """docs 列表（契约 §4）：error_code 仅 failed 携带；软删过滤。"""
    await _kb_or_404(kb_id)
    rows = await db.q(
        "SELECT id AS doc_id, type, title, status, error_code FROM knowledge_doc "
        "WHERE kb_id = :kid AND user_id = :user_id AND deleted_at IS NULL ORDER BY id",
        {"kid": kb_id},
    )
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------- #
# T-034：知识点与小点查询（B17.1 limit/offset 默认 50；AC-005-1 多库隔离）
# --------------------------------------------------------------------------- #
async def list_points(kb_id: int, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
    """kp 列表：order_index 排序、软删过滤、lp_count 纵向子查询（软删 LP 不计）。"""
    await _kb_or_404(kb_id)
    rows = await db.q(
        "SELECT kp.id AS kp_id, kp.title, kp.summary, kp.order_index, "
        "(SELECT COUNT(*) FROM learning_point lp "
        " WHERE lp.kp_id = kp.id AND lp.deleted_at IS NULL) AS lp_count "
        "FROM knowledge_point kp "
        "WHERE kp.kb_id = :kid AND kp.user_id = :user_id AND kp.deleted_at IS NULL "
        "ORDER BY kp.order_index, kp.id LIMIT :lim OFFSET :off",
        {"kid": kb_id, "lim": limit, "off": offset},
    )
    return [dict(r) for r in rows]


async def get_kp_detail(kb_id: int, kp_id: int) -> dict[str, Any]:
    """kp 详情 + lp 摘要列表；kp 不存在/跨库 → #2（契约无 KP 专用码，通用资源码口径）。"""
    await _kb_or_404(kb_id)
    kp = await db.q_one(
        "SELECT id, title, summary FROM knowledge_point "
        "WHERE id = :kid AND kb_id = :kbid AND user_id = :user_id AND deleted_at IS NULL",
        {"kid": kp_id, "kbid": kb_id},
    )
    if kp is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"kp_id": kp_id, "kb_id": kb_id})
    lps = await db.q(
        "SELECT id AS lp_id, title, est_minutes, status, mastery FROM learning_point "
        "WHERE kp_id = :kid AND user_id = :user_id AND deleted_at IS NULL "
        "ORDER BY order_index, id",
        {"kid": kp_id},
    )
    return {
        "kp_id": kp["id"],
        "title": kp["title"],
        "summary": kp["summary"],
        "points": [dict(r) for r in lps],
    }


__all__ = [
    "assert_kb_readable",
    "create_kb",
    "create_link_doc",
    "create_note_doc",
    "create_pdf_doc",
    "delete_kb",
    "get_kp_detail",
    "list_docs",
    "list_kbs",
    "list_points",
]
