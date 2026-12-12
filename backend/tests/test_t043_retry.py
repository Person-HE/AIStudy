"""T-043 媒体重试与失败降级（04-learning-domain.md T-043 验收 3 条）。

映射表（规则→测试落点）：
- 验收 1：任何媒体 failed 时 original_text 保持可用（正文不连坐）；响应面 error_code 语义码。
- 验收 2：gen_text 三败终态後（runs>3，worker 已停自动退避）→ 人工重试 POST lesson/media{text}
  → 同 job 复位 runs=0/pending → 处理成功 → done + content 四模式 JSON。
- 验收 3：重试不产生重复 lesson_media 行（同 lp+media_type 唯一），job 同 id 复用。
- rule 3 技术动作：queue.reset_runs（人工重试复位接口）——直接单测。
- rule 4：MEDIA_DEGRADE_NOTICE 常量冻结值（前端 T-046 复用）。

口径登记：worker「三败→不退避」已由 T-008 worker 测试覆盖（runs>3 → failed），此处不重复。
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from app.ai_core.llm import reset_circuit, set_transport
from app.config.constants import MEDIA_DEGRADE_NOTICE
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs import queue
from tests.conftest import NOW, UNREACHABLE, make_lp
from tests.test_t042_media import LessonTransport, service_request  # 复用测试桩


async def _mark_failed_job_everyway(lp: int) -> int:
    """将 gen_text job 置三败终态（runs=4 模拟 worker runs>3 → status=failed 分支）。"""
    jid = await queue.enqueue("gen_text", {"lp_id": lp})
    await db.execute(
        "UPDATE job_task SET status='failed', runs=4, last_error='AI_OUTPUT_INVALID' "
        "WHERE id = :jid AND user_id = :user_id",
        {"jid": jid},
    )
    return int(jid)


async def _text_job(lp: int) -> dict[str, Any]:
    row = await db.q_one(
        "SELECT id, status, runs, payload, last_error, next_run_at FROM job_task "
        "WHERE type = 'gen_text' AND user_id = :user_id ORDER BY id DESC LIMIT 1",
        {},
    )
    return dict(row)


# --------------------------------------------------------------------------- #
# 验收 1：媒体 failed 时正文仍可读（正文不连坐）
# --------------------------------------------------------------------------- #
async def test_media_failed_body_readable(db_conn):
    lp = await make_lp("未学")
    await db.execute(
        "UPDATE learning_point SET content = :c WHERE id = :lp AND user_id = :user_id",
        {"c": "讲解正文已就绪", "lp": lp},
    )
    await db.execute(
        "INSERT INTO lesson_media (user_id, lp_id, media_type, status, progress, error_code, created_at, updated_at) "
        "VALUES (:user_id, :lp, 'video', 'failed', 0, 'VIDEO_GENERATION_FAILED', :now, :now)",
        {"lp": lp, "now": NOW},
    )
    from app.modules.points import service as points_service

    out = await points_service.get_lesson(lp)
    assert out["original_text"] == "讲解正文已就绪"  # 正文可用（AC-007-2 不连坐）
    assert out["video"]["status"] == "failed"
    assert out["video"]["error_code"] == "VIDEO_GENERATION_FAILED"
    assert out["animation"]["status"] in ("queued", "pending")  # 动画独立呈现
    text = await points_service.get_lesson(lp, part="original")
    assert text == "讲解正文已就绪"  # 读原文不受媒体失败影响


def test_degrade_notice_constant():
    assert MEDIA_DEGRADE_NOTICE == "内容生成失败，可重试；不影响其他学习"  # T-043 rule 4 定值


# --------------------------------------------------------------------------- #
# 验收 2：gen_text 三败 → 人工重试 → runs 归零 → 成功（同 job 复用）
# --------------------------------------------------------------------------- #
async def test_text_retry_resets_runs_and_succeeds(db_conn):
    lp = await make_lp("未学")
    jid = await _mark_failed_job_everyway(lp)
    row = await _text_job(lp)
    assert row["id"] == jid and row["status"] == "failed" and row["runs"] == 4

    r = await service_request(lp, "text")  # 人工重试入口（契约 POST lesson/media）
    assert r["job_id"] == jid  # 同 job 复用（rule 3：reset_runs 复位非新建）
    row2 = await _text_job(lp)
    assert row2["status"] == "pending"  # 复位回 pending
    assert row2["runs"] == 0  # runs 归零
    assert row2["last_error"] is None  # 错误清空
    assert json.loads(row2["payload"]) == {"lp_id": lp}  # payload 复位为纯净载荷

    # 人工重试后 GET lesson：text.status=pending（由已复位 job 推导）
    from app.modules.points import service as points_service

    out = await points_service.get_lesson(lp)
    assert out["text"]["status"] == "pending"
    assert out["text"]["job_id"] == jid

    # 处理成功：content 四模式 JSON 落库（正文可用，验收 1/2 收口；done 由 worker 层落），
    # 自测面以 content 非空 + lesson.text=ready 收口
    set_transport(LessonTransport())
    try:
        from app.jobs.tasks.gen_media import handle_gen_text

        await handle_gen_text(jid, {"lp_id": lp})  # 复用的同 job 处理
    finally:
        set_transport(UNREACHABLE)
    from app.modules.points import service as points_service

    out2 = await points_service.get_lesson(lp)
    assert out2["text"]["status"] == "ready"
    assert "TEXT_GENERATION_FAILED" not in json.dumps(out2["text"])  # 无 #44
    parsed = json.loads(out2["original_text"])
    for k in ("title", "overview", "points", "summary"):
        assert k in parsed


# --------------------------------------------------------------------------- #
# 验收 3：重试不产生重复 lesson_media 行（同 lp+media_type 唯一）
# --------------------------------------------------------------------------- #
async def test_media_retry_unique_row_and_job_reuse(db_conn, monkeypatch: pytest.MonkeyPatch):
    from app.jobs.tasks.gen_media import handle_gen_video
    from app.jobs.tasks import gen_media as gm

    def fake_render(scenes, out_path, *, mode: str, font, ffmpeg: str) -> None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"RIFF" + b"\x00" * 64)

    monkeypatch.setattr(gm, "_render_script", fake_render)
    lp = await make_lp("未学")
    stamp = NOW
    # 首跑失败：media failed 行 + job failed（runs=4）
    jid = await queue.enqueue("gen_video", {"lp_id": lp, "media_type": "video"})
    await db.execute(
        "UPDATE job_task SET status='failed', runs=4, last_error='VIDEO_GENERATION_FAILED' "
        "WHERE id = :jid AND user_id = :user_id",
        {"jid": jid},
    )
    await db.execute(
        "INSERT INTO lesson_media (user_id, lp_id, media_type, status, error_code, created_at, updated_at) "
        "VALUES (:user_id, :lp, 'video', 'failed', 'VIDEO_GENERATION_FAILED', :n, :n)",
        {"lp": lp, "n": stamp},
    )

    r = await service_request(lp, "video")
    assert r["job_id"] == jid  # 同 job 复用（reset）
    assert r["media_id"] is not None
    media_id = r["media_id"]
    row = await db.q_one(
        "SELECT status, error_code, file_path, progress FROM lesson_media "
        "WHERE id = :mid AND user_id = :user_id",
        {"mid": media_id},
    )
    assert row["status"] == "queued"  # 同行 reset
    assert row["error_code"] is None and row["file_path"] is None
    job = await db.q_one(
        "SELECT status, runs FROM job_task WHERE id = :jid AND user_id = :user_id", {"jid": jid}
    )
    assert job["runs"] == 0 and job["status"] == "pending"  # rule 3 复位

    # 处理成功 → ready；行/计数双唯一
    set_transport(LessonTransport())
    try:
        await handle_gen_video(jid, {"lp_id": lp, "media_type": "video"})
    finally:
        set_transport(UNREACHABLE)
    rows_count = await db.q(
        "SELECT id FROM lesson_media WHERE lp_id = :lp AND media_type = 'video' "
        "AND user_id = :user_id",
        {"lp": lp},
    )
    jobs_count = await db.q(
        "SELECT id FROM job_task WHERE type = 'gen_video' AND user_id = :user_id", {}
    )
    assert len(rows_count) == 1  # 无双行（验收 3）
    assert len(jobs_count) == 1  # 无重复 job（同 id 复用）
    row_ok = await db.q_one(
        "SELECT status, file_path FROM lesson_media WHERE id = :mid AND user_id = :user_id",
        {"mid": media_id},
    )
    assert row_ok["status"] == "ready" and row_ok["file_path"].endswith(".webm")


# --------------------------------------------------------------------------- #
# queue.reset_runs 直接单测（rule 3 技术动作）
# --------------------------------------------------------------------------- #
async def test_reset_runs_missing_job_raises(db_conn):
    with pytest.raises(ValueError):
        await queue.reset_runs(999999)


async def test_reset_runs_resets_fields(db_conn):
    jid = await queue.enqueue("gen_text", {"lp_id": 1})
    await db.execute(
        "UPDATE job_task SET status='failed', runs=4, last_error='x' WHERE id = :jid "
        "AND user_id = :user_id",
        {"jid": jid},
    )
    out = await queue.reset_runs(jid, {"lp_id": 2})
    assert out == jid
    row = await db.q_one(
        "SELECT status, runs, last_error, payload FROM job_task WHERE id = :jid "
        "AND user_id = :user_id",
        {"jid": jid},
    )
    assert row["status"] == "pending"
    assert row["runs"] == 0
    assert row["last_error"] is None
    assert json.loads(row["payload"]) == {"lp_id": 2}  # payload 刷新口径


def test_code_44_registry():
    assert ErrorCode.TEXT_GENERATION_FAILED.seq == 44
    assert ErrorCode.TEXT_GENERATION_FAILED.http_status == 500
