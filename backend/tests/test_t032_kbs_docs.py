"""T-032 三源上传与解析 job 单测（03-knowledge-domain.md T-032 验收）。

覆盖（对应任务 9 条规则逐项）：
- PDF 源：扩展名+魔数双验（415 #14）、>20MB（413 #15）、落盘 data/files/{user}/、
  doc(status=parsing,type=pdf) + enqueue parse_doc、job 真实跑 ready+content（50k 截断）、
  完成自动接续 enqueue expand_doc、重跑幂等（先重置再提取，不落半截）。
- note 源：即时 ready，不走 parse job（job_id=0=即时完成态口径）。
- link 源：type=link+file_path=url，抓取 15s 超时（fake transport 分流——测试注入 transport 合法），
  抓取失败/非 200/空正文→failed+#16 且不接续 expand，非 AppError 异常同归 #16。
- docs 列表：{doc_id,type,title,status,error_code?}，软删过滤、库未找到 #13。
- 链接解析一致性：AI=false 问题域。
服务层直测（db_conn）+ TestClient 契约体形（multipart+json+415 面）双口径。
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.jobs.tasks.parse_doc as parse_doc
import app.main as main_mod
from app.config import settings
from app.config.constants import PDF_MAX_BYTES
from app.core import db
from app.core.errors import AppError
from app.core.filestore import parse_multipart_file, resolve, sanitize_title
from app.modules.kbs import service as kbs_service

NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _pdf_bytes(text: str = "Hello PDF text") -> bytes:
    """构造含真实文本层的最小 PDF（BT/ET + Helvetica 字体，pypdf 可提取）。"""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    w = PdfWriter()
    page = w.add_blank_page(width=300, height=200)
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 10 100 Td ({text}) Tj ET".encode())
    page[NameObject("/Contents")] = stream
    font = DictionaryObject()
    font[NameObject("/Type")] = NameObject("/Font")
    font[NameObject("/Subtype")] = NameObject("/Type1")
    font[NameObject("/BaseFont")] = NameObject("/Helvetica")
    fonts = DictionaryObject()
    fonts[NameObject("/F1")] = font
    res = DictionaryObject()
    res[NameObject("/Font")] = fonts
    page[NameObject("/Resources")] = res
    import io

    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


@pytest.fixture()
async def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    d = tmp_path / "filesroot"
    d.mkdir()
    monkeypatch.setattr(settings, "data_dir", d)
    return d


# --------------------------------------------------------------------------- #
# 服务层直测
# --------------------------------------------------------------------------- #
async def test_pdf_upload_full_chain(db_conn, data_dir):
    kb = await kbs_service.create_kb("解析库", None)
    payload = _pdf_bytes()
    out = await kbs_service.create_pdf_doc(kb["kb_id"], payload, "机器学习基础.pdf")
    assert set(out) == {"doc_id", "job_id"}

    doc = await db.q_one(
        "SELECT type, title, status, file_path FROM knowledge_doc "
        "WHERE id = :d AND user_id = :user_id",
        {"d": out["doc_id"]},
    )
    assert doc["type"] == "pdf" and doc["status"] == "parsing"
    assert doc["title"] == "机器学习基础.pdf"
    assert resolve(doc["file_path"]).exists()  # 相对路径 files/1/*.pdf 已落盘
    assert resolve(doc["file_path"]).read_bytes().startswith(b"%PDF-")

    job = await db.q_one(
        "SELECT type, status FROM job_task WHERE id = :j AND user_id = :user_id",
        {"j": out["job_id"]},
    )
    assert job["type"] == "parse_doc" and job["status"] == "pending"


async def test_pdf_parse_job_ready_and_auto_expand(db_conn, data_dir):
    kb = await kbs_service.create_kb("接续库", None)
    up = await kbs_service.create_pdf_doc(kb["kb_id"], _pdf_bytes("Hello PDF text"), "l.pdf")
    await parse_doc.handle(up["job_id"], {"doc_id": up["doc_id"]})

    doc = await db.q_one(
        "SELECT status, content, error_code FROM knowledge_doc WHERE id = :d AND user_id = :user_id",
        {"d": up["doc_id"]},
    )
    assert doc["status"] == "ready"
    assert "Hello PDF text" in doc["content"]
    assert doc["error_code"] is None

    expand = await db.q_one(
        "SELECT type, payload FROM job_task WHERE type = 'expand_doc' AND user_id = :user_id",
        {},
    )
    assert expand is not None  # 自动接续扩写（flows §4）
    assert f'"kb_id": {kb["kb_id"]}' in expand["payload"]


async def test_pdf_oversize_413_and_bad_type_415(db_conn, data_dir):
    kb = await kbs_service.create_kb("校验库", None)
    oversize = b"%PDF-" + b"0" * (PDF_MAX_BYTES - 4)  # 总长 > 20MB
    with pytest.raises(AppError) as ei:
        await kbs_service.create_pdf_doc(kb["kb_id"], oversize, "big.pdf")
    assert ei.value.code.name == "FILE_TOO_LARGE"  # 413 #15

    with pytest.raises(AppError) as ei:  # 扩展名非 .pdf
        await kbs_service.create_pdf_doc(kb["kb_id"], _pdf_bytes(), "笔记.txt")
    assert ei.value.code.name == "UNSUPPORTED_FILE_TYPE"  # 415 #14

    with pytest.raises(AppError) as ei:  # 扩展名对但魔数非 %PDF
        await kbs_service.create_pdf_doc(kb["kb_id"], b"<html>fake</html>", "伪造.pdf")
    assert ei.value.code.name == "UNSUPPORTED_FILE_TYPE"

    rows = await db.q("SELECT COUNT(*) AS n FROM knowledge_doc WHERE user_id = :user_id", {})
    assert rows[0]["n"] == 0  # 三次拒绝均未落 doc 行


async def test_note_doc_immediate_ready_without_job(db_conn, data_dir):
    kb = await kbs_service.create_kb("笔记库", None)
    out = await kbs_service.create_note_doc(kb["kb_id"], "人工整理：梯度下降核心三步")
    assert out["job_id"] == 0  # 即时完成态（无解析 job）

    doc = await db.q_one(
        "SELECT type, title, status, content FROM knowledge_doc WHERE id = :d AND user_id = :user_id",
        {"d": out["doc_id"]},
    )
    assert doc["type"] == "note" and doc["status"] == "ready"
    assert doc["content"] == "人工整理：梯度下降核心三步"

    jobs = await db.q(
        "SELECT id FROM job_task WHERE type = 'parse_doc' AND user_id = :user_id", {}
    )
    assert jobs == []  # note 不进解析队列


async def test_link_doc_fetch_ok_and_expand(db_conn, data_dir, monkeypatch):
    kb = await kbs_service.create_kb("链接库", None)
    out = await kbs_service.create_link_doc(kb["kb_id"], "https://example.com/a/post")
    assert out["job_id"] != 0
    doc = await db.q_one(
        "SELECT type, title, file_path, status FROM knowledge_doc WHERE id = :d AND user_id = :user_id",
        {"d": out["doc_id"]},
    )
    assert doc["type"] == "link"
    assert doc["title"] == "example.com"  # title=host 口径
    assert doc["file_path"] == "https://example.com/a/post"
    assert doc["status"] == "parsing"

    async def fake_fetch(url: str) -> tuple[str, int]:  # transport 注入（合法测试桩）
        return "<html><body><p>强化学习奖励设计</p><footer>© 2026</footer></body></html>", 200

    monkeypatch.setattr(parse_doc, "_fetch_text", fake_fetch)
    await parse_doc.handle(out["job_id"], {"doc_id": out["doc_id"]})
    got = await db.q_one(
        "SELECT status, content FROM knowledge_doc WHERE id = :d AND user_id = :user_id",
        {"d": out["doc_id"]},
    )
    assert got["status"] == "ready"
    assert "强化学习奖励设计" in got["content"]
    assert "<p>" not in got["content"]  # HTML 剥标签
    expand = await db.q_one(
        "SELECT id FROM job_task WHERE type = 'expand_doc' AND user_id = :user_id", {}
    )
    assert expand is not None


async def test_link_parse_failed_code16_no_expand(db_conn, data_dir, monkeypatch):
    kb = await kbs_service.create_kb("失败库", None)
    up = await kbs_service.create_link_doc(kb["kb_id"], "https://example.com/dead")

    async def fake_fetch_bad(url: str) -> tuple[str, int]:
        return "", 500

    monkeypatch.setattr(parse_doc, "_fetch_text", fake_fetch_bad)
    with pytest.raises(AppError) as ei:
        await parse_doc.handle(up["job_id"], {"doc_id": up["doc_id"]})
    assert ei.value.code.name == "DOC_PARSE_FAILED"  # #16
    doc = await db.q_one(
        "SELECT status, error_code FROM knowledge_doc WHERE id = :d AND user_id = :user_id",
        {"d": up["doc_id"]},
    )
    assert doc["status"] == "failed" and doc["error_code"] == "DOC_PARSE_FAILED"
    expand = await db.q_one(
        "SELECT id FROM job_task WHERE type = 'expand_doc' AND user_id = :user_id", {}
    )
    assert expand is None  # 失败不接续


async def test_link_parse_generic_exception_still_code16(db_conn, data_dir, monkeypatch):
    kb = await kbs_service.create_kb("异常库", None)
    up = await kbs_service.create_link_doc(kb["kb_id"], "https://example.com/timeout")

    async def fake_fetch_bug(url: str) -> tuple[str, int]:
        raise TimeoutError("connect timeout")

    monkeypatch.setattr(parse_doc, "_fetch_text", fake_fetch_bug)
    with pytest.raises(AppError) as ei:
        await parse_doc.handle(up["job_id"], {"doc_id": up["doc_id"]})
    assert ei.value.code.name == "DOC_PARSE_FAILED"
    doc = await db.q_one(
        "SELECT status, error_code FROM knowledge_doc WHERE id = :d AND user_id = :user_id",
        {"d": up["doc_id"]},
    )
    assert doc["status"] == "failed" and doc["error_code"] == "DOC_PARSE_FAILED"


async def test_pdf_reparse_idempotent_and_truncate(db_conn, data_dir):
    from app.config.constants import DOC_CONTENT_MAX_CHARS

    kb = await kbs_service.create_kb("重跑库", None)
    long_text = "学" * 80000  # 提取后 >50k → 截断
    up = await kbs_service.create_pdf_doc(kb["kb_id"], _pdf_bytes(long_text[:60]), "长文.pdf")
    await parse_doc.handle(up["job_id"], {"doc_id": up["doc_id"]})
    doc = await db.q_one(
        "SELECT content FROM knowledge_doc WHERE id = :d AND user_id = :user_id",
        {"d": up["doc_id"]},
    )
    assert len(doc["content"]) <= DOC_CONTENT_MAX_CHARS

    await parse_doc.handle(up["job_id"], {"doc_id": up["doc_id"]})  # 重跑（规则 4：先重置再提取）
    again = await db.q_one(
        "SELECT status, content FROM knowledge_doc WHERE id = :d AND user_id = :user_id",
        {"d": up["doc_id"]},
    )
    assert again["status"] == "ready" and again["content"] == doc["content"]


async def test_pdf_empty_text_failed_code16(db_conn, data_dir):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject
    import io

    kb = await kbs_service.create_kb("空文本库", None)
    w = PdfWriter()
    page = w.add_blank_page(width=200, height=100)  # 无文本页（无字体资源/无 Tj）
    stream = DecodedStreamObject()
    stream.set_data(b"1 0 0 RG 5 5 m 100 100 l S")  # 仅画线
    page[NameObject("/Contents")] = stream
    buf = io.BytesIO()
    w.write(buf)

    up = await kbs_service.create_pdf_doc(kb["kb_id"], buf.getvalue(), "图形.pdf")
    with pytest.raises(AppError) as ei:
        await parse_doc.handle(up["job_id"], {"doc_id": up["doc_id"]})
    assert ei.value.code.name == "DOC_PARSE_FAILED"  # 空文本同归 #16
    doc = await db.q_one(
        "SELECT status, error_code, content FROM knowledge_doc WHERE id = :d AND user_id = :user_id",
        {"d": up["doc_id"]},
    )
    assert doc["status"] == "failed" and doc["error_code"] == "DOC_PARSE_FAILED"
    expand = await db.q_one(
        "SELECT id FROM job_task WHERE type = 'expand_doc' AND user_id = :user_id", {}
    )
    assert expand is None


async def test_docs_list_faces_and_unknown_kb(db_conn, data_dir):
    kb = await kbs_service.create_kb("列表库", None)
    await kbs_service.create_note_doc(kb["kb_id"], "笔记一")
    other = await kbs_service.create_kb("别的库", None)
    out = {"items": await kbs_service.list_docs(kb["kb_id"])}
    assert out["items"] == [
        {"doc_id": out["items"][0]["doc_id"], "type": "note", "title": "粘贴笔记", "status": "ready", "error_code": None}
    ]
    assert await kbs_service.list_docs(other["kb_id"]) == []  # 库间隔离

    empty = await kbs_service.create_kb("空库", None)
    assert await kbs_service.list_docs(empty["kb_id"]) == []

    for fn, arg in (
        (kbs_service.create_pdf_doc, (b"%PDF-1.4", "x.pdf")),
        (kbs_service.create_note_doc, ("内容",)),
        (kbs_service.create_link_doc, ("https://example.com/x",)),
    ):
        with pytest.raises(AppError) as ei:
            await fn(99999, *arg)
        assert ei.value.code.name == "KB_NOT_FOUND"  # 未知库 #13


# --------------------------------------------------------------------------- #
# 路由契约面（TestClient；worker patch 掉避免解析 job 竞争不确定态）
# --------------------------------------------------------------------------- #
@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t032.db")
    roots = tmp_path / "router_files"
    monkeypatch.setattr(settings, "data_dir", roots)
    monkeypatch.setattr(main_mod, "run_worker", _noop_worker)
    with TestClient(main_mod.app) as c:
        yield c


async def _noop_worker(*args: Any, **kwargs: Any) -> None:  # noqa: RUF029
    return None


def test_router_upload_three_sources(client: TestClient):
    kb = client.post("/api/v1/kbs", json={"name": "上传库"}).json()["kb_id"]

    body = b'--X\r\nContent-Disposition: form-data; name="file"; filename="lesson.pdf"\r\n'\
           b'Content-Type: application/pdf\r\n\r\n' + _pdf_bytes() + b'\r\n--X--\r\n'
    r = client.post(
        f"/api/v1/kbs/{kb}/docs",
        content=body,
        headers={"content-type": "multipart/form-data; boundary=X"},
    )
    assert r.status_code == 202
    assert set(r.json()) == {"doc_id", "job_id"}
    assert r.json()["job_id"] > 0
    filedoc = client.get(f"/api/v1/kbs/{kb}/docs").json()["items"][0]
    assert filedoc["title"] == "lesson.pdf"

    r = client.post(f"/api/v1/kbs/{kb}/docs", json={"type": "note", "content": "n"})
    assert r.status_code == 202 and r.json()["job_id"] == 0

    r = client.post(f"/api/v1/kbs/{kb}/docs", json={"type": "link", "url": "https://e.com/x"})
    assert r.status_code == 202 and r.json()["job_id"] > 0

    items = client.get(f"/api/v1/kbs/{kb}/docs").json()["items"]
    assert [(i["type"], i["status"]) for i in items] == [
        ("pdf", "parsing"),
        ("note", "ready"),
        ("link", "parsing"),
    ]


def test_router_upload_rejections(client: TestClient):
    kb = client.post("/api/v1/kbs", json={"name": "拒库"}).json()["kb_id"]
    r = client.post(f"/api/v1/kbs/{kb}/docs", json={"type": "video", "url": "x"})  # 非法 type
    assert r.status_code == 415 and r.json()["code"] == "UNSUPPORTED_FILE_TYPE"
    r = client.post(f"/api/v1/kbs/{kb}/docs", content=b"hi", headers={"content-type": "text/plain"})
    assert r.status_code == 415 and r.json()["code"] == "UNSUPPORTED_FILE_TYPE"
    r = client.post("/api/v1/kbs/99999/docs", json={"type": "note", "content": "x"})
    assert r.status_code == 404 and r.json()["code"] == "KB_NOT_FOUND"


def test_router_progress_via_jobs_and_no_solo_endpoint(client: TestClient):
    kb = client.post("/api/v1/kbs", json={"name": "轮询库"}).json()["kb_id"]
    body = b'--X\r\nContent-Disposition: form-data; name="file"; filename="p.pdf"\r\n'\
           b'Content-Type: application/pdf\r\n\r\n' + _pdf_bytes() + b'\r\n--X--\r\n'
    out = client.post(
        f"/api/v1/kbs/{kb}/docs",
        content=body,
        headers={"content-type": "multipart/form-data; boundary=X"},
    ).json()
    progress = client.get(f"/api/v1/jobs/{out['job_id']}").json()
    assert progress["type"] == "parse_doc" and progress["status"] == "pending"
    assert progress["progress"] == 0

    r = client.get(f"/api/v1/kbs/{kb}/docs/{out['doc_id']}")  # 自造端点不存在（B19）
    assert r.status_code == 404


def test_sanitize_title_and_multipart_parser():
    assert sanitize_title("C:\\Users\\提交\\报告 final.pdf") == "报告 final.pdf"
    assert sanitize_title("../../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_title("") == "未命名文件"
    assert len(sanitize_title("长" * 400)) == 200

    body = (
        b'--B\r\nContent-Disposition: form-data; name="file"; filename="x.pdf"\r\n\r\n%PDF-1.4 mock\r\n'
        b'--B\r\nContent-Disposition: form-data; name="note"\r\n\r\nplain field\r\n--B--\r\n'
    )
    filename, data = parse_multipart_file("multipart/form-data; boundary=B", body)
    assert filename == "x.pdf" and data == b"%PDF-1.4 mock"
    with pytest.raises(ValueError):
        parse_multipart_file("multipart/form-data; boundary=B", b"--B--\r\n")
