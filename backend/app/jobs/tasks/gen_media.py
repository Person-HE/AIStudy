"""媒体生成任务体（T-042）：gen_text / gen_video / gen_animation 三handler 注册。

- gen_text：purpose=lesson 产出 A（知识类型驱动 LessonContent，schema 见 app.media.schema）
  → learning_point.content。学习点内每条知识片段独立判定八类知识类型并携带按类型 payload。
- gen_video / gen_animation：purpose=lesson 产出 B（视觉语义化分镜 LessonScript.scenes[]）→
  app.media.renderer 图形词汇表渲染（PIL 逐帧 + ffmpeg 管道合成 WebM，1280×720@24fps；
  布局求解器内容驱动构图；enter/grow/pulse/strike/swap 动画基元——
  零第三方文生视频 API，architecture §4.1 零成本约束）。
- 行态机：lesson_media queued（GET/POST 入队时无行）→ running（本任务体起跑 ensure row，
  进度 0.05→脚本 0.3→渲染 0.7→ready 1.0）。
- 失败：脚本/渲染任一环节失败 → media 行 status=failed + error_code(#18/#19 语义码，
  gen_text 由 job failed + T-041 推导面呈现 #44)；job 交 worker 三退避；
  重试入口 = POST lesson/media（同行 reset + 新 enqueue，无双行——T-043 验收 3）。
- job 级细粒度进度写 payload.progress（GET /jobs/{job_id} running 态读取口）。
"""
from __future__ import annotations

import asyncio
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.filestore import resolve
from app.jobs.worker import register
from app.media.renderer import render_script
from app.media.schema import (  # noqa: F401 — re-export（测试与前端契约单一来源）
    KnowledgeType,
    LessonContent,
    LessonScript,
)

VIDEO_FAILED_CODE = "VIDEO_GENERATION_FAILED"  # #18（lesson_media.error_code 语义层）
ANIM_FAILED_CODE = "ANIMATION_GENERATION_FAILED"  # #19
_TEXT_FAILED_CODE = "TEXT_GENERATION_FAILED"  # #44（gen_text 失败展示层）

_FONT_NAMES = ("msyh.ttc", "msyh.ttf", "simhei.ttf", "simsun.ttc", "DejaVuSans.ttf")
_FONT_DIRS = (
    "C:/Windows/Fonts",
    "/System/Library/Fonts",
    "/usr/share/fonts/truetype/dejavu",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- #
# 结构化脚本产出（ai_core purpose=lesson）
# --------------------------------------------------------------------------- #
async def _ai_lesson(kind: str, lp: dict[str, Any]) -> Any:
    """kind="A"→LessonContent（类型化原文）；kind="B"→LessonScript（视觉语义分镜）。
    用户消息首行声明产出模式；schema 过结构化校验（call_llm 自动重试 1 次 + AI_OUTPUT_INVALID）。"""
    ctx = (
        f"产出模式={kind}\n"
        f"小点标题：{lp['title']}\n"
        f"知识要点摘要：{lp.get('summary') or '（无摘要，可由标题推断范围）'}"
    )
    if kind == "B" and lp.get("content"):
        ctx += f"\n已生成讲解原文（分镜须覆盖其中的类型化片段）：\n{lp['content']}"
    schema = LessonContent if kind == "A" else LessonScript
    res = await call_llm(
        Purpose.LESSON, [{"role": "user", "content": ctx}], schema=schema
    )
    return res.parsed


# --------------------------------------------------------------------------- #
# job 进度与 lesson_media 行维护
# --------------------------------------------------------------------------- #
async def _write_progress(job_id: int, payload: dict[str, Any], progress: float) -> None:
    """细粒度进度写回 job payload（GET /jobs/{job_id} running 态唯一读取口）。"""
    p = dict(payload)
    p["progress"] = round(progress, 3)
    await db.execute(
        "UPDATE job_task SET payload = :p WHERE id = :jid AND user_id = :user_id",
        {"p": json.dumps(p, ensure_ascii=False), "jid": job_id},
    )


async def _mark_media_row(
    lp_id: int, mt: str, status: str, *, progress: float | None = None,
    file_path: str | None = None, error_code: str | None = None,
) -> int:
    """lesson_media 唯一行 ensure（同 lp+media_type 唯一——T-043 验收 3）；返回 media_id。

    无行则 INSERT（首跑 queued→running 落位）；有行则原位 UPDATE（POST media reset
    已把 ready/failed 归 queued；task 体只覆盖 running→终态三态上移）。
    """
    now = _utc_now()
    existing = await db.q_one(
        "SELECT id FROM lesson_media "
        "WHERE lp_id = :lp AND media_type = :mt AND user_id = :user_id AND deleted_at IS NULL",
        {"lp": lp_id, "mt": mt},
    )
    if existing is None:
        cur = await db.execute(
            "INSERT INTO lesson_media "
            "(user_id, lp_id, media_type, status, progress, file_path, error_code, "
            " created_at, updated_at) VALUES "
            "(:user_id, :lp, :mt, :status, :progress, :fp, :ec, :now, :now)",
            {
                "lp": lp_id, "mt": mt, "status": status,
                "progress": progress, "fp": file_path, "ec": error_code, "now": now,
            },
        )
        return int(cur.lastrowid)
    mid = int(existing["id"])
    await db.execute(
        "UPDATE lesson_media SET status = :status, progress = :progress, "
        "file_path = :fp, error_code = :ec, updated_at = :now "
        "WHERE id = :mid AND user_id = :user_id",
        {
            "status": status, "progress": progress, "fp": file_path, "ec": error_code,
            "now": now, "mid": mid,
        },
    )
    return mid


def _media_fail(mt: str, msg: str) -> AppError:
    """媒体管线失败统一映射语义码（脚本/渲染/字体/ffmpeg 缺失均归 #18/#19）。"""
    code = ErrorCode.VIDEO_GENERATION_FAILED if mt == "video" else ErrorCode.ANIMATION_GENERATION_FAILED
    _ = msg
    return AppError(code)


# --------------------------------------------------------------------------- #
# 本地渲染（app.media.renderer：PIL 图形词汇表逐帧 + ffmpeg 管道；零第三方 API）
# --------------------------------------------------------------------------- #
def _fontfile() -> Path | None:
    for d in _FONT_DIRS:
        for name in _FONT_NAMES:
            p = Path(d) / name
            if p.is_file():
                return p
    return None


def _render_script(
    script: LessonScript, out_path: Path, *, mode: str, font: Path, ffmpeg: str
) -> None:
    """同步渲染：视觉语义分镜 → 图形词汇表逐帧 → ffmpeg 管道合成 WebM。
    video/animation 同源视觉；animation 进入节奏更快（_ENTER_DUR 表）。"""
    render_script(script, out_path, mode=mode, font=font, ffmpeg=ffmpeg)


# --------------------------------------------------------------------------- #
# 任务体
# --------------------------------------------------------------------------- #
async def _load_lp(lp_id: int) -> dict[str, Any]:
    row = await db.q_one(
        "SELECT lp.id, lp.title, lp.content, kp.summary "
        "FROM learning_point lp JOIN knowledge_point kp ON kp.id = lp.kp_id "
        "WHERE lp.id = :lp AND lp.user_id = :user_id",
        {"lp": lp_id},
    )
    if row is None:
        raise AppError(ErrorCode.LP_NOT_FOUND, details={"lp_id": lp_id})
    return dict(row)


async def handle_gen_text(job_id: int, payload: Any) -> None:
    """gen_text：purpose=lesson 产出 A → learning_point.content = 类型化 JSON 字符串。"""
    lp_id = int(payload["lp_id"])
    lp = await _load_lp(lp_id)
    content = await _ai_lesson("A", lp)
    if not isinstance(content, LessonContent):  # 防呆（call_llm schema 路径保证）
        raise AppError(ErrorCode.AI_OUTPUT_INVALID)
    await db.execute(
        "UPDATE learning_point SET content = :c, updated_at = :now "
        "WHERE id = :lp AND user_id = :user_id",
        {"c": content.model_dump_json(exclude_none=False), "now": _utc_now(), "lp": lp_id},
    )


async def _run_media(job_id: int, lp_id: int, mt: str, mode: str) -> None:
    payload = {"lp_id": lp_id, "media_type": mt}
    lp = await _load_lp(lp_id)
    await _mark_media_row(lp_id, mt, "running", progress=0.05)
    await _write_progress(job_id, payload, 0.05)  # 起跑（queued→running 已由 claim 内部承接）
    script = await _ai_lesson("B", lp)
    if not isinstance(script, LessonScript):
        raise AppError(ErrorCode.AI_OUTPUT_INVALID)
    await _write_progress(job_id, payload, 0.3)  # 脚本就绪（30%）
    await _mark_media_row(lp_id, mt, "running", progress=0.3)
    ffmpeg = shutil.which("ffmpeg")
    font = _fontfile()
    if ffmpeg is None or font is None:
        raise _media_fail(mt, "缺少 ffmpeg 或可用中文字体，无法本地渲染")
    rel = f"files/{db.LOCAL_USER_ID}/lesson/{lp_id}_{mt}_{uuid.uuid4().hex[:8]}.webm"
    out_path = resolve(rel)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(_render_script, script, out_path, mode=mode, font=font, ffmpeg=ffmpeg)
    await _write_progress(job_id, payload, 0.7)  # 渲染完成（70%）
    await _mark_media_row(lp_id, mt, "ready", progress=1.0, file_path=rel)
    await _write_progress(job_id, payload, 1.0)


def _media_handler(mt: str, mode: str):
    async def handle(job_id: int, payload: Any) -> None:
        lp_id = int(payload["lp_id"])
        semantic = VIDEO_FAILED_CODE if mt == "video" else ANIM_FAILED_CODE  # #18/#19（T-042 rule 4）
        try:
            await _run_media(job_id, lp_id, mt, mode)
        except Exception:
            # 媒体行 error_code 恒媒体语义码（内部原因仅存 job_task.last_error）；
            # 媒体不连坐正文（AC-007-2：原文/动画/答疑仍可用）
            await _mark_media_row(lp_id, mt, "failed", error_code=semantic)
            raise
    return handle


handle_gen_video = _media_handler("video", "video")
handle_gen_animation = _media_handler("animation", "animation")


register("gen_text", handle_gen_text)
register("gen_video", handle_gen_video)
register("gen_animation", handle_gen_animation)


__all__ = [
    "KnowledgeType",
    "LessonContent",
    "LessonScript",
    "handle_gen_text",
    "handle_gen_video",
    "handle_gen_animation",
    "_render_script",
    "_fontfile",
]
