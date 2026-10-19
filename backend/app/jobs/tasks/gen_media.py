"""媒体生成任务体（T-042）：gen_text / gen_video / gen_animation 三handler 注册。

- gen_text：purpose=lesson 产出 A（四模式 JSON 结构 LessonContent）→ learning_point.content。
- gen_video / gen_animation：purpose=lesson 产出 B（分镜 LessonScript.scenes[]）→
  本地模板渲染 WebM（ffmpeg drawtext 中文文字卡；animation 追加淡入淡出占位动画；
  不调第三方文生视频 API——architecture §4.1 零成本约束）。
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
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.filestore import resolve
from app.jobs.worker import register

VIDEO_FAILED_CODE = "VIDEO_GENERATION_FAILED"  # #18（lesson_media.error_code 语义层）
ANIM_FAILED_CODE = "ANIMATION_GENERATION_FAILED"  # #19
_TEXT_FAILED_CODE = "TEXT_GENERATION_FAILED"  # #44（gen_text 失败展示层）
_RENDER_TIMEOUT_S = 300  # error §4：媒体类 job 总预算 10min（脚本 ≤120s + 渲染 ≤300s 余量）

# 渲染模板：640x360 @8fps 文字卡；背景深色护眼
_W, _H, _FPS = 640, 360, 8
_BG = "0x1e293b"
_VBITRATE = "500k"
_KEYINT = _FPS * 4  # 每 4s 一关键帧，回放 seek 友好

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
class _Point(BaseModel):
    """四模式 content 的 points[] 元素（learn-domain T-041 交互口径）。"""

    heading: str = Field(min_length=1, max_length=60)
    body: str = Field(min_length=1, max_length=800)
    formula: str | None = None
    example: str | None = None


class LessonContent(BaseModel):
    """gen_text 落库口径（learning_point.content 四模式 JSON，prédicat domain-model §2）。"""

    title: str = Field(min_length=1, max_length=80)
    overview: str = Field(min_length=1, max_length=400)
    points: list[_Point] = Field(min_length=1, max_length=8)
    summary: str = Field(min_length=1, max_length=400)


class _Scene(BaseModel):
    """分镜卡片：单卡文字卡时长 2~8s，全部凑齐 2~5 卡（占位模板渲染输入）。"""

    idx: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=60)
    narr: str = Field(min_length=1, max_length=400)
    seconds: float = Field(default=3.0, ge=2.0, le=8.0)


class LessonScript(BaseModel):
    """gen_video/gen_animation 渲染输入（scenes[] 顺序即为分镜顺序）。"""

    scenes: list[_Scene] = Field(min_length=2, max_length=5)


async def _ai_lesson(kind: str, lp: dict[str, Any]) -> Any:
    """kind="A"→LessonContent（原文）；kind="B"→LessonScript（媒体分镜）。
    用户消息首行声明产出模式；schema 过结构化校验（call_llm 自动重试 1 次 + AI_OUTPUT_INVALID）。"""
    ctx = (
        f"产出模式={kind}\n"
        f"小点标题：{lp['title']}\n"
        f"知识要点摘要：{lp.get('summary') or '（无摘要，可由标题推断范围）'}"
    )
    if kind == "B" and lp.get("content"):
        ctx += f"\n已生成讲解原文（可拆为分镜）：\n{lp['content']}"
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
# 本地模板渲染（ffmpeg 文字卡 WebM；零成本——本地二进制，无第三方 API）
# --------------------------------------------------------------------------- #
def _fontfile() -> Path | None:
    for d in _FONT_DIRS:
        for name in _FONT_NAMES:
            p = Path(d) / name
            if p.is_file():
                return p
    return None


def _render_cards(
    scenes: list[_Scene], out_path: Path, *, mode: str, font: Path, ffmpeg: str
) -> None:
    """同步 ffmpeg 渲染：每 scene 一张纯色底文字卡（drawtext textfile 免转义），
    video=静态卡；animation=追加淡入淡出（占位动画）。cwd=临时目录（相对路径避盘符转义）。"""
    with tempfile.TemporaryDirectory(prefix="aistudy_lesson_") as tmp:
        tmp_path = Path(tmp)
        font_local = font.name
        shutil.copyfile(font, tmp_path / font_local)
        inputs: list[str] = []
        chains: list[str] = []
        labels: list[str] = []
        for i, sc in enumerate(scenes):
            (tmp_path / f"t{i}.txt").write_text(sc.title, encoding="utf-8")
            (tmp_path / f"n{i}.txt").write_text(sc.narr, encoding="utf-8")
            inputs += ["-f", "lavfi", "-i",
                       f"color=c={_BG}:s={_W}x{_H}:r={_FPS}:d={sc.seconds}"]
            base = (
                f"drawtext=fontfile={font_local}:textfile=t{i}.txt:fontsize=30:"
                "fontcolor=white:x=(w-text_w)/2:y=h*0.3,"
                f"drawtext=fontfile={font_local}:textfile=n{i}.txt:fontsize=20:"
                "fontcolor=0x9ca3af:x=(w-text_w)/2:y=h*0.58"
            )
            if mode == "animation":
                st_out = max(0.0, sc.seconds - 0.5)
                base = f"fade=t=in:st=0:d=0.5,fade=t=out:st={st_out}:d=0.5," + base
            chains.append(f"[{i}:v]{base}[v{i}]")
            labels.append(f"[v{i}]")
        graph = ";".join(chains) + ";" + "".join(labels) + f"concat=n={len(scenes)}:v=1:a=0[out]"
        cmd = [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            *inputs,
            "-filter_complex", graph, "-map", "[out]",
            "-c:v", "libvpx", "-b:v", _VBITRATE, "-g", str(_KEYINT),
            "-r", str(_FPS), str(out_path),
        ]
        proc = subprocess.run(  # noqa: S603 — 参数全内置模板，无用户可控 shell
            cmd, cwd=tmp, capture_output=True, text=True, timeout=_RENDER_TIMEOUT_S,
        )
        if proc.returncode != 0 or not out_path.is_file() or out_path.stat().st_size == 0:
            raise RuntimeError(f"ffmpeg 渲染失败: {(proc.stderr or '')[-800:]}")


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
    """gen_text：purpose=lesson 产出 A → learning_point.content = 四模式 JSON 字符串。"""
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
        raise _media_fail(mt, "缺少 ffmpeg 或可用中文字体，无法本地渲染文字卡")
    rel = f"files/{db.LOCAL_USER_ID}/lesson/{lp_id}_{mt}_{uuid.uuid4().hex[:8]}.webm"
    out_path = resolve(rel)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(_render_cards, script.scenes, out_path, mode=mode, font=font, ffmpeg=ffmpeg)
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
    "LessonContent",
    "LessonScript",
    "handle_gen_text",
    "handle_gen_video",
    "handle_gen_animation",
    "_render_cards",
    "_fontfile",
]
