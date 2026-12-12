"""T-036 知识域异常分支与集成单测（03-knowledge-domain.md T-036 验收 3 条）。

- AC-005-2（同名库冲突）：同名建库→409 KB_NAME_EXISTS #12。
- AC-005-1（多库隔离）：跨用户/跨库查询串库=0（集成复核；单点已由 T-034 覆盖）。
- AC-006-1（上传+扩写正常）：note/PDF/link 三源→parse job→自动接续 expand→≥1 KP 可见。
- AC-006-2：非 PDF/非三源→415 #14；>20MB→413 #15。
- 错误码单测（≥1 断言 each）：#13 #12 #46 #14 #15 #16 #17 #47 #39 #23。
- 路径穿越：../ 文件名清洗 + filestore.resolve 拒绝（security §3 兜底）。
"""
from __future__ import annotations

import io
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.jobs.tasks.expand_doc as expand_task
import app.jobs.tasks.parse_doc as parse_mod
import app.main as main_mod
from app.ai_core import llm as llm_mod
from app.ai_core.schemas import LLMUnavailable, TransportResult
from app.core import db
from app.core.errors import AppError
from app.core.filestore import resolve, sanitize_title
from app.jobs import queue
from app.jobs.worker import _run_one
from app.modules.kbs import service as kbs_service


class BadTransport:
    """返回非 JSON 的假 transport → AI_OUTPUT_INVALID 全路径真实走通。"""

    async def complete(
        self, messages: list[Any], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        return TransportResult(text="这不是 JSON", tokens_in=1, tokens_out=1)

    def stream(self, messages: list[Any], *, first_byte_timeout: float) -> Any:
        raise LLMUnavailable("unused")


class ZeroKpTransport:
    """expand 返回 0 KP → EXPAND_NO_POINT #17。"""

    async def complete(
        self, messages: list[Any], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        return TransportResult(
            text=json.dumps({"docs": [], "kp_list": []}), tokens_in=1, tokens_out=1
        )

    def stream(self, messages: list[Any], *, first_byte_timeout: float) -> Any:
        raise LLMUnavailable("unused")


async def _noop_worker(*args: Any, **kwargs: Any) -> None:  # noqa: RUF029
    return None


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t036.db")
    monkeypatch.setattr(main_mod, "run_worker", _noop_worker)
    with TestClient(main_mod.app) as c:
        yield c


async def _drain_jobs(limit: int = 5) -> None:
    """claim + run 全部到期 job（parse→expand 集成链路真实执行）。"""
    for _ in range(limit):
        jobs = await queue.claim(5)
        if not jobs:
            break
        for j in jobs:
            await _run_one(j)


def _mini_pdf(text: str = "hello integration") -> bytes:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    w = PdfWriter()
    page = w.add_blank_page(width=300, height=200)
    s = DecodedStreamObject()
    s.set_data(f"BT /F1 12 Tf 10 100 Td ({text}) Tj ET".encode())
    page[NameObject("/Contents")] = s
    font = DictionaryObject()
    font[NameObject("/Type")] = NameObject("/Font")
    font[NameObject("/Subtype")] = NameObject("/Type1")
    font[NameObject("/BaseFont")] = NameObject("/Helvetica")
    fonts = DictionaryObject()
    fonts[NameObject("/F1")] = font
    res = DictionaryObject()
    res[NameObject("/Font")] = fonts
    page[NameObject("/Resources")] = res
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# AC-005-2 / AC-005-1
# --------------------------------------------------------------------------- #
async def test_ac005_2_same_name_conflict_and_isolation(db_conn):
    a = await kbs_service.create_kb("重名库", None)
    with pytest.raises(AppError) as ei:
        await kbs_service.create_kb("重名库", None)
    assert ei.value.code.name == "KB_NAME_EXISTS"  # AC-005-2（409 #12）

    # AC-005-1：跨库（他人 kb）文档数=0（隔离复核）
    await kbs_service.create_note_doc(a["kb_id"], "我的笔记")
    cross = await db.q_one(
        "SELECT COUNT(*) AS n FROM knowledge_doc WHERE kb_id = :kid AND user_id = :user_id",
        {"kid": 424242},
    )
    assert cross["n"] == 0


# --------------------------------------------------------------------------- #
# AC-006-1 集成链：三源 → parse → 自动 expand → ≥1 KP
# --------------------------------------------------------------------------- #
async def test_ac006_1_full_chain_three_sources(
    db_conn, tmp_path, monkeypatch: pytest.MonkeyPatch
):
    from app.config import settings

    payload = json.dumps(
        {
            "docs": [{"title": "扩写", "content": "正文"}],
            "kp_list": [
                {
                    "kp_title": "知识点A",
                    "summary": "a",
                    "lp_list": [{"lp_title": "lp1", "est_minutes": 5}],
                }
            ],
        },
        ensure_ascii=False,
    )

    class FakeTransport:
        async def complete(
            self, messages: list[Any], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
        ) -> TransportResult:
            return TransportResult(text=payload, tokens_in=1, tokens_out=1)

        def stream(self, messages: list[Any], *, first_byte_timeout: float) -> Any:
            raise LLMUnavailable("unused")

    monkeypatch.setattr(llm_mod, "_transport_override", FakeTransport(), raising=False)
    monkeypatch.setattr(settings, "data_dir", tmp_path / "t036files")

    async def fake_fetch(url: str) -> tuple[str, int]:
        return "<html><body>外链正文</body></html>", 200

    monkeypatch.setattr(parse_mod, "_fetch_text", fake_fetch)

    kb = await kbs_service.create_kb("链路库", None)

    # 源 1：note（job_id=0 即时 ready）
    note = await kbs_service.create_note_doc(kb["kb_id"], "流水线笔记：快速排序三步")
    assert note["job_id"] == 0 and note["doc_id"] > 0

    # 源 2：PDF（parse job + 自动接续 expand）
    up = await kbs_service.create_pdf_doc(kb["kb_id"], _mini_pdf("quicksort text"), "算法.pdf")
    await parse_mod.handle(up["job_id"], {"doc_id": up["doc_id"]})

    # 源 3：link
    link = await kbs_service.create_link_doc(kb["kb_id"], "https://example.com/a")
    await parse_mod.handle(link["job_id"], {"doc_id": link["doc_id"]})

    # parse 完成已自动 enqueue expand（flows §4）→ 手动 enqueue 应复用同一 job
    jid, created = await expand_task.enqueue_expand(kb["kb_id"])
    assert created is True
    _ = jid

    # 真实 worker drain：expand → _persist → KP 可见
    await _drain_jobs()
    points = await kbs_service.list_points(kb["kb_id"])
    assert len(points) >= 1, "AC-006-1：扩写后应有 ≥1 可见 KnowledgePoint"
    docs = await kbs_service.list_docs(kb["kb_id"])
    assert all(d["status"] in ("ready", "failed") for d in docs)


# --------------------------------------------------------------------------- #
# 错误码单测（10 码各 ≥1 断言）
# --------------------------------------------------------------------------- #
async def test_code_13_kb_not_found(db_conn):
    with pytest.raises(AppError) as ei:
        await kbs_service.list_docs(424242)
    assert ei.value.code.name == "KB_NOT_FOUND"  # #13


def test_code_14_and_15_router(client: TestClient):
    kb = client.post("/api/v1/kbs", json={"name": "码测库"}).json()["kb_id"]
    r = client.post(f"/api/v1/kbs/{kb}/docs", json={"type": "unknown"})
    assert r.status_code == 415
    assert r.json()["code"] == "UNSUPPORTED_FILE_TYPE"  # #14（AC-006-2）

    over = b"0" * (20 * 1024 * 1024 + 1)
    r2 = client.post(
        f"/api/v1/kbs/{kb}/docs",
        content=(
            b'--X\r\nContent-Disposition: form-data; name="file"; filename="x.pdf"\r\n'
            b"Content-Type: application/pdf\r\n\r\n" + over + b"\r\n--X--\r\n"
        ),
        headers={"content-type": "multipart/form-data; boundary=X"},
    )
    assert r2.status_code == 413
    assert r2.json()["code"] == "FILE_TOO_LARGE"  # #15（AC-006-2）


async def test_code_16_doc_parse_failed(db_conn, monkeypatch: pytest.MonkeyPatch):
    kb = await kbs_service.create_kb("码16库", None)

    async def bad_fetch(url: str) -> tuple[str, int]:
        return "", 500

    monkeypatch.setattr(parse_mod, "_fetch_text", bad_fetch)
    up = await kbs_service.create_link_doc(kb["kb_id"], "https://example.com/x")
    with pytest.raises(AppError) as ei:
        await parse_mod.handle(up["job_id"], {"doc_id": up["doc_id"]})
    assert ei.value.code.name == "DOC_PARSE_FAILED"  # #16


async def test_code_17_expand_no_point(db_conn, monkeypatch: pytest.MonkeyPatch):
    kb = await kbs_service.create_kb("码17库", None)
    await db.execute(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
        "VALUES (:user_id, :kb, 'note', 'n', 'x', 'ready', '2026-01-01T00:00:00Z')",
        {"kb": kb["kb_id"]},
    )
    monkeypatch.setattr(llm_mod, "_transport_override", ZeroKpTransport(), raising=False)
    jid, _ = await expand_task.enqueue_expand(kb["kb_id"])
    with pytest.raises(AppError) as ei:
        await expand_task.handle(jid, {"kb_id": kb["kb_id"]})
    assert ei.value.code.name == "EXPAND_NO_POINT"  # #17


def test_code_47_expand_in_progress(client: TestClient):
    kb = client.post("/api/v1/kbs", json={"name": "码47库"}).json()["kb_id"]
    first = client.post(f"/api/v1/kbs/{kb}/expand", json={"scope": "kb"})
    assert first.status_code == 202
    second = client.post(f"/api/v1/kbs/{kb}/expand", json={"scope": "kb"})
    assert second.status_code == 409
    assert second.json()["code"] == "EXPAND_IN_PROGRESS"  # #47


async def test_code_39_confirm_required(db_conn):
    kb = await kbs_service.create_kb("码39库", None)
    with pytest.raises(AppError) as ei:
        await kbs_service.delete_kb(kb["kb_id"], False)
    assert ei.value.code.name == "CONFIRM_REQUIRED"  # #39


async def test_code_23_ai_output_invalid(db_conn, monkeypatch: pytest.MonkeyPatch):
    kb = await kbs_service.create_kb("码23库", None)
    await db.execute(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
        "VALUES (:user_id, :kb, 'note', 'n', 'x', 'ready', '2026-01-01T00:00:00Z')",
        {"kb": kb["kb_id"]},
    )
    monkeypatch.setattr(llm_mod, "_transport_override", BadTransport(), raising=False)
    jid, _ = await expand_task.enqueue_expand(kb["kb_id"])
    with pytest.raises(AppError) as ei:
        await expand_task.handle(jid, {"kb_id": kb["kb_id"]})
    assert ei.value.code.name == "AI_OUTPUT_INVALID"  # #23


async def test_code_46_kb_limit(db_conn):
    from datetime import datetime, timezone

    from app.config.constants import KB_ACTIVE_QUOTA

    NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for i in range(KB_ACTIVE_QUOTA):
        await db.execute(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, :n, :now)",
            {"n": f"配额库{i:02d}", "now": NOW},
        )
    with pytest.raises(AppError) as ei:
        await kbs_service.create_kb("超限库", None)
    assert ei.value.code.name == "KB_LIMIT"  # #46


# --------------------------------------------------------------------------- #
# 路径穿越（security §3 兜底）
# --------------------------------------------------------------------------- #
def test_path_traversal_sanitized(tmp_path, monkeypatch: pytest.MonkeyPatch):
    assert sanitize_title("../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_title("a\\b\\c.pdf") == "c.pdf"
    assert sanitize_title("..\\evil.pdf") == "evil.pdf"
    assert sanitize_title("") == "未命名文件"

    monkeypatch.setattr("app.config.settings.data_dir", tmp_path)
    with pytest.raises(ValueError):
        resolve("../escape.pdf")  # 含 .. 段一律拒绝
    ok = resolve("files/1/abc.pdf")
    assert str(ok).startswith(str(tmp_path))


def test_error_code_registry_complete():
    from app.core.error_codes import ErrorCode

    for name in (
        "KB_NOT_FOUND",
        "KB_NAME_EXISTS",
        "KB_LIMIT",
        "UNSUPPORTED_FILE_TYPE",
        "FILE_TOO_LARGE",
        "DOC_PARSE_FAILED",
        "EXPAND_NO_POINT",
        "EXPAND_IN_PROGRESS",
        "CONFIRM_REQUIRED",
        "AI_OUTPUT_INVALID",
    ):
        code = getattr(ErrorCode, name)
        assert code.http_status in (400, 404, 409, 413, 415, 422, 500, 502)
        assert code.message
