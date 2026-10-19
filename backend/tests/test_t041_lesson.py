"""T-041 lesson 查询与首访侧效应（04-learning-domain.md T-041 验收 5 条）。

映射表（task 规则→测试落点）：
- 验收 1 首 GET「未学→学习中」迁移+gen_text/gen_video/gen_animation job 入队；二次 GET 无新迁移无新 job。
- 验收 2 已掌握 LP GET lesson 纯读不回退状态；待检/检中亦纯读。
- 验收 3 content 未生成 → original_text=""、text.status=pending（含 job_id）。
- 验收 4 pending 期间 ?part=original 请求原文→404 #20（details 带 job_id）；生成完成后→plain 文本；
  failed→空串（正文不连坐面）。
- 验收 5 幂等副作用注册表 core/idempotent.py 可枚举且仅 interaction-spec §5 清单条目。

口径登记：?part=original 为用户裁定 2026-10-19 方案 B（契约无独立读原文端点；
主响应恒 200+original 空串占位轮询）。
"""
from __future__ import annotations

import sqlite3
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.idempotent import IDEMPOTENT_SIDES, LESSON_SIDE_KEYS
from tests.conftest import NOW, make_lp


async def _noop_worker(*args: Any, **kwargs: Any) -> None:  # noqa: RUF029
    return None


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t041.db")
    monkeypatch.setattr(main_mod, "run_worker", _noop_worker)
    monkeypatch.setattr("app.config.settings.data_dir", tmp_path / "files")
    with TestClient(main_mod.app) as c:
        yield c


async def service_get_lesson(lp: int, part: str | None = None) -> dict[str, Any]:
    from app.modules.points import service as points_service

    return await points_service.get_lesson(lp, part)


async def _text_job_rows() -> list[dict[str, Any]]:
    return await db.q(
        "SELECT id, status, payload FROM job_task WHERE type = :t AND user_id = :user_id",
        {"t": "gen_text"},
    )


async def _media_job_count(jt: str) -> int:
    rows = await db.q(
        "SELECT id FROM job_task WHERE type = :t AND user_id = :user_id", {"t": jt}
    )
    return len(rows)


# --------------------------------------------------------------------------- #
# 验收 1：首访副作用 + 二次幂等
# --------------------------------------------------------------------------- #
async def test_first_get_migrates_and_jobs(db_conn):
    lp = await make_lp("未学")
    out = await service_get_lesson(lp)

    row = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": lp},
    )
    assert row["status"] == "学习中"  # 幂等副作用① 隐式迁移
    assert out["lp"]["status"] == "学习中"
    assert out["text"]["status"] == "pending"
    assert out["text"]["job_id"] > 0
    assert len(await _text_job_rows()) == 1  # gen_text 入队一次

    out2 = await service_get_lesson(lp)
    assert out2["text"]["job_id"] == out["text"]["job_id"]  # 复用同 job（防抖）
    assert len(await _text_job_rows()) == 1  # 二次 GET 无新 job（验收 1）
    assert await _media_job_count("gen_video") == 1
    assert await _media_job_count("gen_animation") == 1


async def test_media_jobs_enqueued_once_each(db_conn):
    lp = await make_lp("未学")
    await service_get_lesson(lp)
    assert await _media_job_count("gen_video") == 1
    assert await _media_job_count("gen_animation") == 1
    await service_get_lesson(lp)  # 二次 GET：无 media 行但 pending/running 复用——不重复入队
    assert await _media_job_count("gen_video") == 1
    assert await _media_job_count("gen_animation") == 1


async def test_failed_text_job_not_reenqueue(db_conn):
    """failed 终态不自动重排（T-043 rule 2 tiebreak）：重试入口=POST lesson/media {text}。"""
    lp = await make_lp("未学")
    out = await service_get_lesson(lp)
    await db.admin_execute("UPDATE job_task SET status='failed' WHERE user_id=1")
    _ = out
    await service_get_lesson(lp)
    rows = await _text_job_rows()
    assert len(rows) == 1  # 不新增
    assert rows[0]["status"] == "failed"  # 保持 failed 可见


# --------------------------------------------------------------------------- #
# 验收 2/3：状态不回退 + original 占位
# --------------------------------------------------------------------------- #
async def test_mastery_no_regression(db_conn):
    lp = await make_lp("已掌握")
    out = await service_get_lesson(lp)
    row = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": lp},
    )
    assert row["status"] == "已掌握"  # 纯读（验收 2：不回退）
    assert out["lp"]["status"] == "已掌握"


async def test_pending_state_pure_read(db_conn):
    lp = await make_lp("待检")
    out = await service_get_lesson(lp)
    assert out["lp"]["status"] == "待检"


async def test_checked_state_pure_read(db_conn):
    lp2 = await make_lp("检中")
    out2 = await service_get_lesson(lp2)
    assert out2["lp"]["status"] == "检中"  # 检中不迁移不回退


async def test_needsReview_implicit_migrate(db_conn):
    """需复习→学习中（边⑧）——constitution 一.16 第二种隐式迁移（重新学）。"""
    lp = await make_lp("需复习")
    out = await service_get_lesson(lp)
    assert out["lp"]["status"] == "学习中"
    row = await db.q_one(
        "SELECT status FROM learning_point WHERE id = :lp AND user_id = :user_id", {"lp": lp}
    )
    assert row["status"] == "学习中"


async def test_content_empty_original_placeholder(db_conn):
    lp = await make_lp("未学")
    out = await service_get_lesson(lp)
    assert out["original_text"] == ""  # 验收 3：空串占位
    assert out["text"]["status"] == "pending"
    assert "error_code" not in out["text"]
    assert out["lp"]["est_minutes"] > 0


async def test_ready_content_original_visible(db_conn):
    lp = await make_lp("学习中")
    await db.execute(
        "UPDATE learning_point SET content = :c WHERE id = :lp AND user_id = :user_id",
        {"c": "示例讲解节选", "lp": lp},
    )
    out = await service_get_lesson(lp)
    assert out["original_text"] == "示例讲解节选"
    assert out["text"]["status"] == "ready"
    assert "job_id" not in out["text"]  # ready 无 job_id（契约可选键省略）


# --------------------------------------------------------------------------- #
# 验收 4：?part=original（方案 B，用户裁定）
# --------------------------------------------------------------------------- #
async def test_part_original_pending_raises_code20(db_conn):
    lp = await make_lp("未学")
    _ = await service_get_lesson(lp)  # 入队 gen_text → pending
    with pytest.raises(AppError) as ei:
        await service_get_lesson(lp, part="original")
    assert ei.value.code == ErrorCode.LESSON_NOT_GENERATED  # #20
    assert ei.value.details["lp_id"] == lp
    assert ei.value.details["job_id"] > 0


async def test_part_original_after_ready_returns_text(db_conn):
    lp = await make_lp("学习中")
    _ = await service_get_lesson(lp)
    await db.execute(
        "UPDATE learning_point SET content = :c WHERE id = :lp AND user_id = :user_id",
        {"c": "已生成全文本", "lp": lp},
    )
    text = await service_get_lesson(lp, part="original")
    assert text == "已生成全文本"  # 生成完成后正常返回（验收 4 后半）


async def test_part_original_failed_returns_empty(db_conn):
    lp = await make_lp("未学")
    _ = await service_get_lesson(lp)  # pending job
    await db.admin_execute("UPDATE job_task SET status='failed' WHERE type='gen_text' AND user_id=1")
    text = await service_get_lesson(lp, part="original")
    assert text == ""  # failed 空串（正文不连坐读面）


# --------------------------------------------------------------------------- #
# 路由面（HTTP 层）+ LP_NOT_FOUND #30
# --------------------------------------------------------------------------- #
async def test_router_faces(client: TestClient):
    r999 = client.get("/api/v1/points/999999/lesson")
    assert r999.status_code == 404
    assert r999.json()["code"] == "LP_NOT_FOUND"  # #30

    lp = _seed_lp()
    r2 = client.get(f"/api/v1/points/{lp}/lesson")
    assert r2.status_code == 200
    body = r2.json()
    for k in ("lp", "original_text", "text", "video", "animation"):
        assert k in body
    assert body["text"]["status"] == "pending"
    assert body["video"]["status"] == "queued"
    assert body["animation"]["status"] == "queued"

    r3 = client.get(f"/api/v1/points/{lp}/lesson?part=original")
    assert r3.status_code == 404
    assert r3.json()["code"] == "LESSON_NOT_GENERATED"  # #20


def _seed_lp() -> int:
    """TestClient 的独立 db（t041.db）：kb→kp→lp 三层种子（admin 直插）。"""
    conn = sqlite3.connect(main_mod.DB_PATH)
    try:
        conn.execute(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (1, 't041-路由库', ?)", (NOW,)
        )
        conn.execute(
            "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
            "VALUES (1, (SELECT id FROM knowledge_base WHERE user_id=1), 'kp', '', 1, ?)", (NOW,)
        )
        sql = (
            "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
            "VALUES (1, (SELECT id FROM knowledge_point WHERE user_id=1), '研讨', 5, '未学', 1, ?)"
        )
        cur = conn.execute(sql, (NOW,))
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def _seed_mark_ready(lp: int, text: str) -> None:
    conn = sqlite3.connect(main_mod.DB_PATH)
    try:
        conn.execute(
            "UPDATE learning_point SET content = ? WHERE id = ?", (text, lp)
        )
        conn.commit()
    finally:
        conn.close()


def test_router_part_original_ready(client: TestClient):
    """ready 后 ?part=original 返回 plain 文本（router 面）。"""
    lp = _seed_lp()
    _seed_mark_ready(lp, "路由原文已就绪")
    r = client.get(f"/api/v1/points/{lp}/lesson?part=original")
    assert r.status_code == 200
    assert r.text == "路由原文已就绪"


# --------------------------------------------------------------------------- #
# 验收 5：幂等副作用注册表
# --------------------------------------------------------------------------- #
def test_idempotent_registry_enumerable():
    keys = {s.key for s in IDEMPOTENT_SIDES}
    assert LESSON_SIDE_KEYS <= keys
    assert len(keys) == 4  # 仅清单条目（lesson 3 条 + GET /me 首访建号）
    for s in IDEMPOTENT_SIDES:
        assert s.endpoint.startswith(("GET /points/{lp_id}/lesson", "GET /me"))
        assert s.description


def test_code_20_registry():
    code = ErrorCode.LESSON_NOT_GENERATED
    assert code.seq == 20 and code.http_status == 404
    assert code.message == "原文生成中，请稍候或重试"
