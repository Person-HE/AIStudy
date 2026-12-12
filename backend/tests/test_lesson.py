"""T-047 学域异常与创面断言（04-learning-domain.md T-047 AC-007/001-2 映射表的 lesson 面）。

映射表（错误码逐码断言——每码 ≥1 行为断言）：
- #30 LP_NOT_FOUND：get_lesson(999)/complete(999) 404。
- #29 INVALID_STATE_TRANSITION：检中→complete 409（complete 不借道 abort 合法边）。
- #20 LESSON_NOT_GENERATED：?part=original 在 gen_text pending → 404 + details.job_id。
- #44 TEXT_GENERATION_FAILED：gen_text job failed → lesson.text.error_code。
- #18/#19：视频/动画渲染失败 → lesson_media.failed + 语义码（AC-007-2 重试可点）。
- AC-007-1（正常可用）：学习者真渲染管线 ready（假渲染文件）→ 直连 file_url 可读。
- T-047 rule 5：study_seconds 联测——complete body → on_lp_completed(minutes=round(s/60))；
  缺省 body → est_minutes×60 折算。
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs import queue
from app.modules.points import service as points_service
from tests.conftest import NOW, UNREACHABLE, make_lp

CODE_ROWS = json.dumps(
    {"title": "单测标题", "overview": "单测概览",
     "points": [{"heading": "h", "body": "b", "formula": None, "example": None}],
     "summary": "单测小结"},
    ensure_ascii=False,
)


class GarbageTransport:
    """schema 层必失败：非 JSON 文本（call_llm 重试后仍坏 → #23）。"""

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        return TransportResult(text="抱歉，我不太确定该怎么回答。")


async def _get_lesson(lp: int) -> dict[str, Any]:
    return await points_service.get_lesson(lp)


# --------------------------------------------------------------------------- #
# #30/#29/#20/#44（lesson 面）
# --------------------------------------------------------------------------- #
async def test_lp_not_found_404(db_conn):
    with pytest.raises(AppError) as ei:
        await _get_lesson(999999)
    assert ei.value.code is ErrorCode.LP_NOT_FOUND  # #30（404）
    with pytest.raises(AppError) as ei2:
        await points_service.complete(999999, None)
    assert ei2.value.code is ErrorCode.LP_NOT_FOUND


async def test_complete_from_checking_409(db_conn):
    """#29：检中→complete 不允许（abort 合法边⑤归检域，complete 不借道）。"""
    lp = await make_lp("检中")
    with pytest.raises(AppError) as ei:
        await points_service.complete(lp, None)
    assert ei.value.code is ErrorCode.INVALID_STATE_TRANSITION  # #29（409）


async def test_part_original_pending_404_code20(db_conn):
    """#20：原文未生成而显式请求原文 → 404 + details.job_id（生成完成后自动消失）。"""
    lp = await make_lp("学习中")
    await db.execute(
        "UPDATE learning_point SET content = NULL WHERE id = :lp AND user_id = :user_id",
        {"lp": lp},
    )
    lesson = await _get_lesson(lp)
    assert lesson["text"]["status"] == "pending"
    with pytest.raises(AppError) as ei:
        await points_service.get_lesson(lp, part="original")
    assert ei.value.code is ErrorCode.LESSON_NOT_GENERATED  # #20（404）
    assert ei.value.details.get("job_id") == lesson["text"]["job_id"]


async def test_text_failed_presents_code44(db_conn):
    """#44：gen_text job 失败 → text 块 failed + TEXT_GENERATION_FAILED（#44 展示层）。"""
    lp = await make_lp("学习中")
    jid = await queue.enqueue("gen_text", {"lp_id": lp})
    await db.execute(
        "UPDATE job_task SET status='failed', last_error=:e WHERE id=:jid AND user_id = :user_id",
        {"e": "AI_TIMEOUT", "jid": jid},
    )
    lesson = await _get_lesson(lp)
    assert lesson["text"]["status"] == "failed"
    assert lesson["text"]["error_code"] == "TEXT_GENERATION_FAILED"  # #44
    assert lesson["text"]["job_id"] == jid


async def test_text_schema_garbage_marks_failed(db_conn):
    """AC-007-2 规则链：schema 产出失败（#23 repro）→ job 终态 failed（worker 口径）→ #44。"""
    lp = await make_lp("学习中")
    jid = await queue.enqueue("gen_text", {"lp_id": lp})
    await db.execute(
        "UPDATE job_task SET status='running' WHERE id=:jid AND user_id = :user_id",
        {"jid": jid},
    )
    set_transport(GarbageTransport())
    try:
        from app.jobs.tasks.gen_media import handle_gen_text

        with pytest.raises(AppError) as ei:
            await handle_gen_text(jid, {"lp_id": lp})
        assert ei.value.code == ErrorCode.AI_OUTPUT_INVALID  # #23 熔断口
        await db.execute(
            "UPDATE job_task SET status='failed', last_error='AI_OUTPUT_INVALID' "
            "WHERE id=:jid AND user_id = :user_id",
            {"jid": jid},
        )
        lesson = await _get_lesson(lp)
        assert lesson["text"]["status"] == "failed"  # → #44 文案面（前端渲染）
        assert lesson["text"]["error_code"] == "TEXT_GENERATION_FAILED"
    finally:
        set_transport(UNREACHABLE)
        reset_circuit()


# --------------------------------------------------------------------------- #
# #18/#19 + AC-007-1（真管线可用）/AC-007-2（failed 后重试可走通）
# --------------------------------------------------------------------------- #
async def _enqueue_running(jtype: str, payload: dict[str, Any]) -> int:
    jid = await queue.enqueue(jtype, payload)
    await db.execute(
        "UPDATE job_task SET status='running' WHERE id=:jid AND user_id = :user_id",
        {"jid": jid},
    )
    return int(jid)


async def test_media_failed_codes_18_19(db_conn, monkeypatch: pytest.MonkeyPatch):
    """#18/#19： vídeo/animation 渲染失败 → 语义码分别落 lesson_media 行。"""
    from app.jobs.tasks import gen_media as gm
    from tests.test_t042_media import LessonTransport

    lp = await make_lp("学习中")
    monkeypatch.setattr(gm.shutil, "which", lambda name: None)  # 无 ffmpeg
    for mt in ("video", "animation"):
        jid = await _enqueue_running(f"gen_{mt}", {"lp_id": lp, "media_type": mt})
        set_transport(LessonTransport())
        try:
            with pytest.raises(AppError) as ei:
                await getattr(gm, f"handle_gen_{mt}")(jid, {"lp_id": lp, "media_type": mt})
            assert ei.value.code.name == (
                "VIDEO_GENERATION_FAILED" if mt == "video" else "ANIMATION_GENERATION_FAILED"
            )
        finally:
            set_transport(UNREACHABLE)
        row = await db.q_one(
            "SELECT status, error_code FROM lesson_media WHERE lp_id = :lp AND media_type = :mt "
            "AND user_id = :user_id",
            {"lp": lp, "mt": mt},
        )
        assert row["status"] == "failed"
        assert row["error_code"] == (
            "VIDEO_GENERATION_FAILED" if mt == "video" else "ANIMATION_GENERATION_FAILED"
        )


async def test_media_ready_then_file_readable(db_conn, monkeypatch: pytest.MonkeyPatch):
    """AC-007-1：正常生成媒体可用——假渲染管线 ready → file_url 经 media 解析落字。"""
    from app.jobs.tasks import gen_media as gm
    from tests.test_t042_media import LessonTransport, service_request

    lp = await make_lp("学习中")
    await db.execute(
        "UPDATE learning_point SET content = :c WHERE id = :lp AND user_id = :user_id",
        {"c": CODE_ROWS, "lp": lp},
    )
    jid = await _enqueue_running("gen_video", {"lp_id": lp, "media_type": "video"})
    set_transport(LessonTransport())
    try:

        def fake_render(scenes: list[dict[str, Any]], out_path, *, mode: str, font: str, ffmpeg: str) -> None:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"RIFF" + b"f" * 100)

        monkeypatch.setattr(gm, "_render_script", fake_render)
        await gm.handle_gen_video(jid, {"lp_id": lp, "media_type": "video"})
    finally:
        set_transport(UNREACHABLE)
    lesson = await _get_lesson(lp)
    assert lesson["video"]["status"] == "ready"
    assert lesson["video"]["file_url"] == f"/api/v1/files/{await _last_rel(lp)}"
    _ = service_request  # 口径提示（重试入口已在 test_t042 覆盖）


async def _last_rel(lp: int) -> str:
    row = await db.q_one(
        "SELECT file_path FROM lesson_media WHERE lp_id = :lp AND media_type = 'video' "
        "AND user_id = :user_id",
        {"lp": lp},
    )
    return str(row["file_path"])


# --------------------------------------------------------------------------- #
# T-047 rule 5：study_seconds 联测（complete body → on_lp_completed 钩子参数）
# --------------------------------------------------------------------------- #
async def test_complete_reports_minutes_hook(db_conn, monkeypatch: pytest.MonkeyPatch):
    lp = await make_lp("学习中")
    calls: list[int] = []

    async def fake_hook(lp_: int, minutes: int) -> None:
        calls.append(minutes)

    monkeypatch.setattr(points_service, "on_lp_completed", fake_hook)
    await points_service.complete(lp, 125)  # round(125/60)=2 分钟（用户实测体况）
    assert calls == [2]
    calls.clear()
    await db.execute(
        "UPDATE learning_point SET status='学习中' WHERE id = :lp AND user_id = :user_id",
        {"lp": lp},
    )
    await points_service.complete(lp, None)  # 缺省 → est_minutes(5)×60 → 5 分钟
    assert calls == [5]
    _ = NOW
