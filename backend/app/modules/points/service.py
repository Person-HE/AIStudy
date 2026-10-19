"""points 服务（T-026 complete / T-041 lesson；契约 §5、flows §5、constitution 一.16、B3/B6 口径）。

映射表（02-ding-domain.md T-026 + 04-learning-domain.md T-041 业务规则→实现位置）：
- T-026 规则 1 POST /points/{lp_id}/complete body {study_seconds:int?} → complete()：
  当前 status=学习中 → tx 内 update_lp_status(lp_id,'待检')（白名单边②，唯一入口）
  + 学习时长汇总钩子 on_lp_completed(lp_id, minutes)（T-061 填充，本任务空实现占位）。
- T-026 规则 2 status≠学习中一律 409 #29：complete 前置断言（当前态必须=学习中）+
  update_lp_status 白名单兜底。前置断言必要：检中→待检 是 abort 合法边⑤（AC-010-2，
  由检域 abort 端点消费），complete 不能借它放行检中态；同理已掌握→待检 反向迁移不发生（验收 3）；
  无隐式两跳、无 200 幂等（B3 修正，刷新场景由 GET lesson 幂等副作用承接=T-041）。
- T-026 规则 3 study_seconds 缺省=est_minutes×60；minutes=round(study_seconds/60)，
  study_seconds 非负（负值→422 #1）。
- lp 不存在→状态机 #30 LP_NOT_FOUND（404；码表语义=小点不存在，非本任务发明映射）。
- T-041 规则 1 GET /points/{lp_id}/lesson → get_lesson()：五段聚合响应
  {lp, original_text, text, video, animation}——lesson 是聚合视图非表（rule 4，
  text 由 learning_point.content + job_task(gen_text,payload.lp_id) 推导、
  video/animation 由 lesson_media 行 + gen_* job 推导）。
- T-041 rule 1.b/c/d 幂等副作用（constitution 一.16 权威清单，core/idempotent.py 可枚举）：
  ① status∈{未学,需复习} → 同 tx 隐式迁移 学习中（未学→学习中=边①、需复习→学习中=边⑧，
     已掌握/学习中/待检/检中 纯读不迁移——验收 2「已掌握不回退」）；
  ② content 为空 → enqueue gen_text（幂等：无 pending/running 且无 failed 终态；
     failed 不自动重排——重试入口=POST lesson/media {text}（T-043 rule 2），否则与
     「人工重试重置 runs=0」语义打架，登记裁定）；
  ③ 无 lesson_media 行 → enqueue gen_video/gen_animation（幂等同上，payload
     {lp_id, media_type}——T-042 消费方口径）。
- T-041 rule 1.a 读原文意图（?part=original，用户裁定 2026-10-19——B6/D7）：契约 §5
  未标独立「读原文」端点，主响应五段恒 200（original 空串占位轮询依赖 200 载荷，
  frontend §3.5）。显式 part=original 语义=只读取原文文本：text.status=ready→plain 文本；
  pending→404 LESSON_NOT_GENERATED #20（details 含 job_id，生成完成后自动消失）；
  failed→空串（契约「生成失败时为空串」，AC-007-2 不连坐）。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Optional

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs import queue
from app.modules.files.service import media_url
from app.core.status_machine import update_lp_status


def on_lp_completed(lp_id: int, minutes: int) -> None:
    """学完时长汇总钩子（T-061 填充 learning_record upsert；本任务空实现占位）。"""
    return None


async def complete(lp_id: int, study_seconds: int | None) -> dict[str, Any]:
    async with db.tx():
        row = await db.q_one(
            "SELECT status, est_minutes FROM learning_point "
            "WHERE id = :lp AND user_id = :user_id AND deleted_at IS NULL",
            {"lp": lp_id},
        )
        if row is None:
            raise AppError(ErrorCode.LP_NOT_FOUND, details={"lp_id": lp_id})
        # T-026 规则 2 前置断言：检中→待检 是 abort 合法边⑤，complete 不借道放行非学习中态
        if row["status"] != "学习中":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                details={"lp_id": lp_id, "from": row["status"], "to": "待检"},
            )
        seconds = study_seconds if study_seconds is not None else row["est_minutes"] * 60  # 规则 3 缺省
        await update_lp_status(lp_id, "待检")  # 规则 1：白名单边②，唯一入口
        on_lp_completed(lp_id, round(seconds / 60))
    return {"lp_id": lp_id, "status": "待检"}


# --------------------------------------------------------------------------- #
# T-041：lesson 聚合视图与幂等副作用
# --------------------------------------------------------------------------- #
_TEXT_JOB_TYPE = "gen_text"
_MEDIA_JOB_TYPES = {"video": "gen_video", "animation": "gen_animation"}
_TEXT_FAILED_CODE = "TEXT_GENERATION_FAILED"  # #44（T-043 rule 2：gen_text 失败语义码）


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _enqueue_if_absent(job_type: str, payload: dict[str, Any]) -> int:
    """幂等入队：同 type+payload 已 pending/running → 复用其 job_id（先查后写，防抖内核）。"""
    rows = await db.q(
        "SELECT id, payload FROM job_task WHERE type = :t AND status IN ('pending', 'running') "
        "AND user_id = :user_id",
        {"t": job_type},
    )
    for r in rows:
        try:
            p = json.loads(r["payload"]) if r["payload"] else {}
        except json.JSONDecodeError:
            continue
        if p == payload:
            return int(r["id"])
    return await queue.enqueue(job_type, payload)


async def _text_block(lp_id: int, content_empty: bool) -> dict[str, Any]:
    """text 段推导（rule 1.c/rule 4）：content 空 → gen_text（无 pending/running 且无 failed 才入队，
    failed 不自动重排——重试入口=POST lesson/media {text}（T-043 rule 2），否则与
    「人工重试重置 runs=0」打架，裁定登记）；状态由最近一条 gen_text job 推导。"""
    if not content_empty:
        return {"status": "ready"}  # content 已生成（done 或更早落库）→ ready（original 可见）
    rows = await db.q(
        "SELECT id, status, payload FROM job_task WHERE type = :t AND user_id = :user_id "
        "ORDER BY id DESC",
        {"t": _TEXT_JOB_TYPE},
    )
    latest: Optional[dict[str, Any]] = None
    for r in rows:
        try:
            p = json.loads(r["payload"]) if r["payload"] else {}
        except json.JSONDecodeError:
            continue
        if p.get("lp_id") == lp_id:
            latest = {"id": int(r["id"]), "status": r["status"]}
            break
    if latest is not None and latest["status"] in ("pending", "running"):
        return {"status": "pending", "job_id": latest["id"]}
    if latest is not None and latest["status"] == "failed":
        return {"status": "failed", "job_id": latest["id"], "error_code": _TEXT_FAILED_CODE}
    if latest is not None and latest["status"] == "done":
        return {"status": "ready"}  # done+content 空为 T-042 落库口径外（同 tx 保证），防呆
    job_id = await _enqueue_if_absent(_TEXT_JOB_TYPE, {"lp_id": lp_id})
    return {"status": "pending", "job_id": job_id}


async def get_lesson(lp_id: int, part: Optional[str] = None) -> Any:
    """GET /points/{lp_id}/lesson（契约 §5）+ 幂等副作用 + ?part=original 读原文（方案 B）。"""
    async with db.tx() as _conn:
        lp = await db.q_one(
            "SELECT id, title, est_minutes, status, mastery, content FROM learning_point "
            "WHERE id = :lp AND user_id = :user_id AND deleted_at IS NULL",
            {"lp": lp_id},
        )
        if lp is None:
            raise AppError(ErrorCode.LP_NOT_FOUND, details={"lp_id": lp_id})

        # 幂等副作用①：未学→学习中（边①）/ 需复习→学习中（边⑧，重新学）；其余纯读不迁移
        migrated = lp["status"] in ("未学", "需复习")
        if migrated:
            await update_lp_status(lp_id, "学习中")

        content = lp["content"] or ""
        text_block = await _text_block(lp_id, content_empty=not lp["content"])

        media_states: dict[str, Any] = {}
        for mt, jt in _MEDIA_JOB_TYPES.items():
            row = await db.q_one(
                "SELECT id, status, progress, file_path, error_code FROM lesson_media "
                "WHERE lp_id = :lp AND media_type = :mt AND user_id = :user_id "
                "AND deleted_at IS NULL ORDER BY id DESC",
                {"lp": lp_id, "mt": mt},
            )
            if row is None:
                await _enqueue_if_absent(jt, {"lp_id": lp_id, "media_type": mt})
                media_states[mt] = {"status": "queued"}
            elif row["status"] == "ready":
                media_states[mt] = {
                    "media_id": row["id"],
                    "status": "ready",
                    "progress": 1.0,
                    "file_url": media_url(row["file_path"]),  # T-042：/api/v1/files 下载通道
                }
            elif row["status"] == "failed":
                media_states[mt] = {
                    "media_id": row["id"],
                    "status": "failed",
                    "progress": 0.0,
                    "error_code": row["error_code"],
                }
            else:  # queued/running
                media_states[mt] = {
                    "media_id": row["id"],
                    "status": row["status"],
                    "progress": float(row["progress"]) if row["progress"] is not None else 0.0,
                }

    if part == "original":  # 方案 B（用户裁定 2026-10-19）：?part=original → 只读原文文本
        if text_block["status"] == "pending":
            raise AppError(
                ErrorCode.LESSON_NOT_GENERATED,
                details={"lp_id": lp_id, "job_id": text_block.get("job_id")},
            )
        return content or ""

    lesson = {
        "lp": {
            "lp_id": lp["id"],
            "title": lp["title"],
            "est_minutes": lp["est_minutes"],
            "status": "学习中" if migrated else lp["status"],
            "mastery": lp["mastery"],
        },
        "original_text": content,
        "text": text_block,
        "video": media_states["video"],
        "animation": media_states["animation"],
    }
    return lesson


async def request_media(lp_id: int, media_type: str) -> dict[str, Any]:
    """POST /points/{lp_id}/lesson/media（契约 §5；T-042 规则 1 + 用户裁定渲染口径）。

    - text：gen_text 重试入口（#44 语义；先清半截 content——T-043 rule 2 同落）。
    - video/animation：
      * 无行/无活跃 job → enqueue（行由任务体 running 时建立，GET/POST 两入口一致）；
      * 同 media_type 已有 pending/running job → 202 幂等复用同 job_id（防抖，验收 1）；
      * 行 ready/failed → 同行 reset（status=queued、清 file_path/progress/error_code）
        + 新 enqueue（done job 不被复用；**不产生重复 lesson_media 行**——T-043 验收 3）。
    - 202 响应 {media_id?, job_id}：text 或行未建时 media_id 省略（契约 Optional）。
    """
    async with db.tx():
        row = await db.q_one(
            "SELECT id FROM learning_point "
            "WHERE id = :lp AND user_id = :user_id AND deleted_at IS NULL",
            {"lp": lp_id},
        )
        if row is None:
            raise AppError(ErrorCode.LP_NOT_FOUND, details={"lp_id": lp_id})
        if media_type == "text":
            await db.execute(
                "UPDATE learning_point SET content = NULL, updated_at = :now "
                "WHERE id = :lp AND user_id = :user_id",
                {"now": _utc_now(), "lp": lp_id},
            )
            job_id = await _enqueue_if_absent(_TEXT_JOB_TYPE, {"lp_id": lp_id})
            return {"job_id": job_id}
        job_type = _MEDIA_JOB_TYPES[media_type]
        payload = {"lp_id": lp_id, "media_type": media_type}
        row = await db.q_one(
            "SELECT id, status, progress, file_path, error_code FROM lesson_media "
            "WHERE lp_id = :lp AND media_type = :mt AND user_id = :user_id "
            "AND deleted_at IS NULL",
            {"lp": lp_id, "mt": media_type},
        )
        job_id = await _enqueue_if_absent(job_type, payload)
        if row is not None and row["status"] not in ("queued", "running"):
            # ready/failed → 同行 reset 重渲（唯一行判定：同 lp+media_type 软删除外全查）
            await db.execute(
                "UPDATE lesson_media SET status = 'queued', progress = NULL, "
                "file_path = NULL, error_code = NULL, updated_at = :now "
                "WHERE id = :mid AND user_id = :user_id",
                {"now": _utc_now(), "mid": row["id"]},
            )
        if row is not None and row["status"] in ("queued", "running"):
            return {"media_id": row["id"], "job_id": job_id}
        return {"job_id": job_id}


__all__ = ["complete", "on_lp_completed", "get_lesson", "request_media"]
