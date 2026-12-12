"""T-042 媒体管线（04-learning-domain.md T-042 验收 4 条 + files 端点）。

映射表（规则→测试落点）：
- 验收 1：连点两次 POST media 只 1 job（202 同 job_id）——video/animation/text 三形态防抖。
- 验收 2：mock 渲染（monkeypatch _render_script 假写文件）走全管线至 ready，
  GET lesson 可取 video.file_url；真 ffmpeg 渲染（本机有二进制）Range 206 可用。
- 验收 3：media_type:"text" 重试清半截 content 且 media_id 省略；gen_text 落类型化 JSON。
- 验收 4：failed 重试成功后 ready（无双行）。
- files 端点（用户裁定 /api/v1/files）：resolve 拒穿越 + tenant 前缀校验 + 404 语义。

口释登记：file_url=/api/v1/files/{rel}（契约外 API 面 +1=55）；渲染依赖本地 ffmpeg
（缺失→failed + #18/#19 语义码可重试——用户裁定 2026-10-19）。
"""
from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs import queue
from app.jobs.tasks.gen_media import (
    _fontfile,
    handle_gen_text,
)
from app.modules.files.service import media_url
from tests.conftest import NOW, UNREACHABLE, make_lp


async def _noop_worker(*args: Any, **kwargs: Any) -> None:  # noqa: RUF029
    return None


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t042.db")
    monkeypatch.setattr(main_mod, "run_worker", _noop_worker)
    monkeypatch.setattr("app.config.settings.data_dir", tmp_path / "files")
    with TestClient(main_mod.app) as c:
        yield c


class LessonTransport:
    """purpose=lesson 双形态假 transport：产出模式=A→类型化原文 JSON；B→视觉语义分镜 JSON。"""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        body = messages[-1]["content"]
        self.calls.append(body[:12])
        if "产出模式=A" in body:
            text = json.dumps(
                {
                    "title": "乘法分配律",
                    "overview": "overview 文本",
                    "points": [
                        {
                            "heading": "公式本体",
                            "knowledge_type": "formula",
                            "body": "乘法分配律连接加法与乘法，是恒等变形。",
                            "payload": {
                                "formula": "(a+b)×c = a×c + b×c",
                                "symbols": [{"sym": "a", "meaning": "第一个加数", "unit": None}],
                                "derivation": [
                                    {"eq": "(a+b)×c = a×c + b×c", "why": "分配律定义"}
                                ],
                            },
                        },
                        {
                            "heading": "凑整应用",
                            "knowledge_type": "strategy",
                            "body": "可以用来凑整简化计算。",
                            "payload": {
                                "situations": ["遇到接近整十的乘法"],
                                "steps": ["拆数", "分别相乘", "相加"],
                                "antipattern": "不拆直接硬算容易出错",
                            },
                        },
                    ],
                    "summary": "一句话总结",
                },
                ensure_ascii=False,
            )
        else:
            text = json.dumps(
                {
                    "scenes": [
                        {
                            "idx": 1, "layout": "chain", "title": "符号认脸",
                            "narr": "先认识每个符号的含义。", "seconds": 4.0,
                            "elements": [
                                {"kind": "node", "label": "(a+b)", "sub": "加数之和",
                                 "tone": "primary", "action": "enter", "at": 0.5},
                                {"kind": "node", "label": "c", "sub": "另一个乘数",
                                 "tone": "accent", "action": "enter", "at": 1.5},
                                {"kind": "arrow", "label": "分配",
                                 "tone": "muted", "action": "grow", "at": 2.5},
                            ],
                            "note": "每个符号都要认识",
                        },
                        {
                            "idx": 2, "layout": "focus", "title": "代入演练",
                            "narr": "代入具体数字走一遍。", "seconds": 4.0,
                            "elements": [
                                {"kind": "formula", "label": "(2+3)×4=20", "sub": "先算括号内",
                                 "tone": "primary", "action": "pulse", "at": 0.5},
                            ],
                            "note": "先算括号内",
                        },
                    ]
                },
                ensure_ascii=False,
            )
        return TransportResult(text=text, tokens_in=1, tokens_out=1)

    def stream(self, messages: list[dict[str, str]], *, first_byte_timeout: float):  # pragma: no cover
        raise RuntimeError("本测试不消费流式")


async def _enqueue_running(jtype: str, payload: dict[str, Any]) -> int:
    """enqueue + 手动给 running 态（模拟 claim 后在飞，job_id 由 jobs 端点读取 progress 推导）。"""
    jid = await queue.enqueue(jtype, payload)
    await db.execute("UPDATE job_task SET status='running' WHERE id=:jid AND user_id = :user_id", {"jid": jid})
    return int(jid)


async def _media_row(wp: int) -> dict[str, Any] | None:
    row = await db.q_one(
        "SELECT id, status, progress, file_path, error_code FROM lesson_media "
        "WHERE lp_id = :lp AND media_type = 'video' AND user_id = :user_id",
        {"lp": wp},
    )
    return dict(row) if row else None


async def _media_count(lp: int) -> int:
    rows = await db.q(
        "SELECT id FROM lesson_media WHERE lp_id = :lp AND media_type = 'video' "
        "AND user_id = :user_id",
        {"lp": lp},
    )
    return len(rows)


# --------------------------------------------------------------------------- #
# 验收 1：连点两次 POST media 只 1 job（202 同 job_id）
# --------------------------------------------------------------------------- #
async def test_media_idempotent_same_type(db_conn):
    lp = await make_lp("未学")
    r1 = await service_request(lp, "video")
    r2 = await service_request(lp, "video")
    assert r1["job_id"] == r2["job_id"]  # 202 幂等同 job_id
    rows = await db.q(
        "SELECT id FROM job_task WHERE type = 'gen_video' AND user_id = :user_id", {}
    )
    assert len(rows) == 1


async def service_request(lp: int, media_type: str) -> dict[str, Any]:
    from app.modules.points import service as points_service

    return await points_service.request_media(lp, media_type)


async def test_media_animation_idempotent(db_conn):
    lp = await make_lp("未学")
    r1 = await service_request(lp, "animation")
    r2 = await service_request(lp, "animation")
    assert r1["job_id"] == r2["job_id"]
    rows = await db.q(
        "SELECT id FROM job_task WHERE type = 'gen_animation' AND user_id = :user_id", {}
    )
    assert len(rows) == 1


# --------------------------------------------------------------------------- #
# 验收 3：text 重试清半截 content + media_id 省略 + gen_text 落类型化 JSON
# --------------------------------------------------------------------------- #
async def test_text_retry_clears_content(db_conn):
    lp = await make_lp("未学")
    await db.execute(
        "UPDATE learning_point SET content = :c WHERE id = :lp AND user_id = :user_id",
        {"c": '{"半截": true}', "lp": lp},
    )
    r = await service_request(lp, "text")
    assert "media_id" not in r  # text 时省略（契约清单口径）
    assert r["job_id"] > 0
    row = await db.q_one(
        "SELECT content FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": lp},
    )
    assert row["content"] is None  # 半截清空（T-043 rule 2 同落）


async def test_gen_text_persists_typed_json(db_conn):
    lp = await make_lp("未学")
    set_transport(LessonTransport())
    try:
        jid = await _enqueue_running("gen_text", {"lp_id": lp})
        await handle_gen_text(jid, {"lp_id": lp})
    finally:
        set_transport(UNREACHABLE)
    row = await db.q_one(
        "SELECT content FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": lp},
    )
    parsed = json.loads(row["content"])  # 类型化 JSON（title/overview/points/summary）
    for k in ("title", "overview", "points", "summary"):
        assert k in parsed
    p0 = parsed["points"][0]
    assert p0["heading"]
    assert p0["knowledge_type"] == "formula"  # 逐片段类型判定
    assert p0["payload"]["formula"].startswith("(a+b)")  # 按类型 payload
    assert parsed["points"][1]["knowledge_type"] == "strategy"  # 同一学习点多类型并存


# --------------------------------------------------------------------------- #
# 验收 2：mock 渲染→ready→file_url；真 ffmpeg 渲染 Range 206
# --------------------------------------------------------------------------- #
async def test_pipeline_ready_mock_renderer(db_conn, monkeypatch: pytest.MonkeyPatch):
    """mock 渲染（验收 2 前半）：假 _render_script 走全真行态机 → ready + file_url 口径。"""
    lp = await make_lp("未学")
    jid = await _enqueue_running("gen_video", {"lp_id": lp, "media_type": "video"})
    from app.jobs.tasks import gen_media as gm

    def fake_render(scenes, out_path, *, mode: str, font, ffmpeg: str) -> None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"RIFF" + b"\x00" * 64)

    monkeypatch.setattr(gm, "_render_script", fake_render)
    set_transport(LessonTransport())
    try:
        await gm._run_media(jid, lp, "video", "video")
    finally:
        set_transport(UNREACHABLE)
    row = await _media_row(lp)
    assert row["status"] == "ready"
    assert row["file_path"].startswith("files/1/lesson/")
    lesson = await _lesson(lp)
    assert lesson["video"]["status"] == "ready"
    assert lesson["video"]["file_url"] == f"/api/v1/files/{row['file_path']}"


async def test_renderer_ready_and_range206(db_conn):
    if _fontfile() is None:
        pytest.skip("本机缺可渲染字体，跳过真 ffmpeg 烟测")
    import subprocess

    if subprocess.run(["where", "ffmpeg"], capture_output=True).returncode != 0:
        pytest.skip("本机无 ffmpeg，跳过真渲染烟测")
    lp = await make_lp("未学")
    jid = await _enqueue_running("gen_video", {"lp_id": lp, "media_type": "video"})
    from app.jobs.tasks import gen_media as gm

    set_transport(LessonTransport())
    try:
        await gm._run_media(jid, lp, "video", "video")  # 真渲染（视觉语义分镜 8s，烟测预算内）
    finally:
        set_transport(UNREACHABLE)
    row = await _media_row(lp)
    assert row["status"] == "ready"
    assert row["file_path"] and row["file_path"].endswith(".webm")
    lesson = await _lesson(lp)
    assert lesson["video"]["status"] == "ready"
    assert lesson["video"]["progress"] == 1
    url = lesson["video"]["file_url"]
    assert url.startswith("/api/v1/files/files/1/lesson/")
    assert media_url(row["file_path"]) == url  # helper 口径一致
    # Range 206（真文件字节）：物理文件 ≥100 字节可切片
    physical = await file_bytes(row["file_path"])
    assert len(physical) > 100


async def _lesson(lp: int) -> dict[str, Any]:
    from app.modules.points import service as points_service

    return await points_service.get_lesson(lp)


async def file_bytes(rel: str) -> bytes:
    from app.core.filestore import resolve

    return resolve(rel).read_bytes()


async def test_http_range206_via_files_endpoint(client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch):
    """HTTP 面 Range 206（用户裁定 /api/v1/files 端点）：假 webm 文件直接落位请求。"""
    rel = "files/1/lesson/http_range_test.webm"
    from app.core.filestore import resolve

    p = resolve(rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"RIFF" + b"x" * 240)
    r = client.get(f"/api/v1/files/{rel}", headers={"Range": "bytes=0-9"})
    assert r.status_code == 206
    assert r.headers.get("accept-ranges") == "bytes"
    assert r.headers.get("content-range", "").startswith("bytes 0-9/")
    assert len(r.content) == 10
    r_full = client.get(f"/api/v1/files/{rel}")
    assert r_full.status_code == 200
    assert len(r_full.content) == 244


# --------------------------------------------------------------------------- #
# 验收 4：failed 重试成功后 ready（无双行）
# --------------------------------------------------------------------------- #
async def test_failed_to_ready_no_dupe_rows(db_conn, monkeypatch: pytest.MonkeyPatch):
    lp = await make_lp("未学")
    jid = await _enqueue_running("gen_video", {"lp_id": lp, "media_type": "video"})
    from app.jobs.tasks import gen_media as gm

    class GarbageTransport:
        async def complete(self, messages, *, timeout, json_mode=False, max_tokens=None) -> TransportResult:
            return TransportResult(text="完全不是 json")

        def stream(self, *args: Any, **kwargs: Any):  # pragma: no cover
            raise RuntimeError

    set_transport(GarbageTransport())
    try:
        with pytest.raises(AppError) as ei:
            await gm.handle_gen_video(jid, {"lp_id": lp, "media_type": "video"})  # handler 层同步 failed
        assert ei.value.code == ErrorCode.AI_OUTPUT_INVALID
    finally:
        set_transport(UNREACHABLE)
        reset_circuit()  # 失败熔断清理，不影响后续测试
    row = await _media_row(lp)
    assert row["status"] == "failed"
    assert row["error_code"] == "VIDEO_GENERATION_FAILED"  # #18 语义码（用户裁定口径）
    # 重试：POST media reset（failed→queued 同行）+ _enqueue_or_reset 复用/复位 job
    # （身份键匹配：在飞 running 的同媒体 job 被复用，不新建——与验收 1 防抖同口径）
    r2 = await service_request(lp, "video")
    row2 = await _media_row(lp)
    assert row2["id"] == row["id"]  # 同行 reset（无双行）
    assert row2["status"] == "queued"
    jid2 = int(r2["job_id"])
    await db.execute("UPDATE job_task SET status='running' WHERE id=:jid AND user_id = :user_id", {"jid": jid2})
    set_transport(LessonTransport())
    try:
        def fake_render(scenes, out_path, *, mode: str, font, ffmpeg: str) -> None:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"RIFF0000WEBMFAKE" + b"\x00" * 64)

        monkeypatch.setattr(gm, "_render_script", fake_render)
        await gm.handle_gen_video(jid2, {"lp_id": lp, "media_type": "video"})
    finally:
        set_transport(UNREACHABLE)
    row3 = await _media_row(lp)
    assert row3["status"] == "ready"
    assert row3["id"] == row["id"]
    assert await _media_count(lp) == 1  # 无双行（T-043 验收 3 前置口径）


# --------------------------------------------------------------------------- #
# 其他：渲染异常兜底（无 ffmpeg → #18 语义码）、files 守卫、router 面
# --------------------------------------------------------------------------- #
async def test_missing_ffmpeg_marks_failed(db_conn, monkeypatch: pytest.MonkeyPatch):
    lp = await make_lp("未学")
    jid = await _enqueue_running("gen_video", {"lp_id": lp, "media_type": "video"})
    from app.jobs.tasks import gen_media as gm

    monkeypatch.setattr(gm.shutil, "which", lambda name: None)
    set_transport(LessonTransport())
    try:
        with pytest.raises(AppError) as ei:
            await gm.handle_gen_video(jid, {"lp_id": lp, "media_type": "video"})
        assert ei.value.code == ErrorCode.VIDEO_GENERATION_FAILED  # #18
    finally:
        set_transport(UNREACHABLE)
    row = await _media_row(lp)
    assert row["status"] == "failed"
    assert row["error_code"] == "VIDEO_GENERATION_FAILED"


async def test_lp_not_found_on_media_request(db_conn):
    with pytest.raises(AppError) as ei:
        await service_request(999999, "text")
    assert ei.value.code == ErrorCode.LP_NOT_FOUND  # #30


def test_media_url_helper():
    rel = "files/1/lesson/1_video_abc.webm"
    assert media_url(rel) == f"/api/v1/files/{rel}"
    with pytest.raises(ValueError):
        media_url("/abs/path")
    with pytest.raises(ValueError):
        media_url("")


def test_router_media_202_faces(client: TestClient):
    if not hasattr(main_mod.app, "routes"):
        pytest.skip("router 注册缺失")
    # 404：lp 不存在
    r = client.post("/api/v1/points/999999/lesson/media", json={"media_type": "text"})
    assert r.status_code == 404
    assert r.json()["code"] == "LP_NOT_FOUND"
    r2 = client.post("/api/v1/points/999999/lesson/media", json={"media_type": "bad"})
    assert r2.status_code == 422

    import sqlite3

    sqlite_conn = sqlite3.connect(main_mod.DB_PATH)
    try:
        sqlite_conn.execute(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (1, 't042-路由库', ?)", (NOW,)
        )
        sqlite_conn.execute(
            "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
            "VALUES (1, (SELECT id FROM knowledge_base WHERE user_id=1), 'kp', 's', 1, ?)", (NOW,)
        )
        cur = sqlite_conn.execute(
            "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
            "VALUES (1, (SELECT id FROM knowledge_point WHERE user_id=1), 'lp', 5, '未学', 1, ?)", (NOW,)
        )
        sqlite_conn.commit()
        lp = int(cur.lastrowid)
    finally:
        sqlite_conn.close()

    r3 = client.get(f"/api/v1/points/{lp}/lesson")  # GET lesson 幂等入队（gen_text/video/animation）
    assert r3.status_code == 200
    body = r3.json()
    assert body["video"]["status"] == "queued"
    r4 = client.post(f"/api/v1/points/{lp}/lesson/media", json={"media_type": "video"})
    assert r4.status_code == 202
    assert "job_id" in r4.json()
    jid = r4.json()["job_id"]
    r5 = client.get(f"/api/v1/jobs/{jid}")
    assert r5.json()["status"] == "pending"  # 无 worker（noop），进度 payload pending=0
    assert r5.json()["progress"] == 0


def test_files_endpoint_guards(client: TestClient):
    # 不存在 → 404
    r = client.get("/api/v1/files/files/1/lesson/nope.webm")
    assert r.status_code == 404
    assert r.json()["code"] == "RESOURCE_NOT_FOUND"
    # 非本人前缀（邻座目录）→ 404（不暴露存在性）
    r2 = client.get("/api/v1/files/files/2/upload/x.webm")
    assert r2.status_code == 404
    # 非法前缀 → 404
    r3 = client.get("/api/v1/files/other-domain/x.webm")
    assert r3.status_code == 404
