"""T-038 知识域红线自检（03-knowledge-domain.md T-038；constitution 一.4/一.11、二.5/二.7）。

- 扫描面：scripts/check_constitution.py 的 knowledge 段（kn-* 六探测）对真实代码 0 命中；
  负例注入（坏 service/filestore/llm 假文件指向）各至少 1 命中可抓。
- 行为面（白名单不可绕过 + uuid 不暴露 + wrap_user_data + 无正文入日志）：
  - evil.exe.pdf（按最后扩展 .pdf 判且 magic 真实） → 落盘 uuid 化 + title 脱敏不含路径；
  - x.exe + 伪 %PDF- 头 → 415 #14（内容嗅探不得替代白名单）；
  - x.pdf + 无 %PDF- 魔数 → 415 #14（magic 双检兜住伪装）；
  - expand 全链 user 消息以 <<<USER_DATA>>> 包裹；日志记录无正文串。
"""
from __future__ import annotations

import io
import json
import logging
from pathlib import Path
from typing import Any

import pytest

from app.ai_core import llm as llm_mod
from app.ai_core.schemas import LLMUnavailable, TransportResult
from app.core import db
from app.core.errors import AppError
from app.core.filestore import resolve, sanitize_title
from app.jobs import queue
from app.jobs.worker import _run_one
from app.modules.kbs import service as kbs_service
import importlib.util

REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = REPO_ROOT / "scripts" / "check_constitution.py"
_spec = importlib.util.spec_from_file_location("check_constitution", _SCRIPT)
cn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cn)


def _mini_pdf(text: str = "evil doc") -> bytes:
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
# 扫描面：0 命中 + 负例可抓
# --------------------------------------------------------------------------- #
def test_scan_knowledge_clean_on_real_code():
    assert cn.scan_knowledge() == []


def test_probe_catches_bad_service_without_magic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bad = tmp_path / "service.py"
    bad.write_text("def f(x):\n    if x.endswith('.pdf'):\n        pass\n", encoding="utf-8")
    monkeypatch.setattr(cn, "KN_SERVICE", bad)
    hits = cn.scan_knowledge()
    assert any(h.startswith("kn-pdf-doublecheck") for h in hits)


def test_probe_catches_bad_filestore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bad = tmp_path / "filestore.py"
    bad.write_text(
        "def save_upload(user_id, filename):\n"
        "    target = DATA / filename\n"
        "def resolve(rel):\n"
        "    return DATA / rel\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(cn, "KN_FILESTORE", bad)
    hits = cn.scan_knowledge()
    assert any(h.startswith("kn-uuid-upload") for h in hits)
    assert any(h.startswith("kn-user-path") for h in hits)
    assert any(h.startswith("kn-traversal-guard") for h in hits)


def test_probe_catches_unwrapped_llm(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bad = tmp_path / "llm.py"
    bad.write_text("messages.append({'role': 'user', 'content': raw})\n", encoding="utf-8")
    monkeypatch.setattr(cn, "KN_LLM", bad)
    hits = cn.scan_knowledge()
    assert any(h.startswith("kn-llm-wrap") for h in hits)


def test_body_log_probe_regex():
    assert cn.KN_BODY_LOG_RE.search('print("save", doc["content"])')
    assert cn.KN_BODY_LOG_RE.search('logger.info("full_text=%s", full_text)')
    assert not cn.KN_BODY_LOG_RE.search('logger.info("job done tokens=%s", n)')


# --------------------------------------------------------------------------- #
# 行为面：白名单/双检/uuid/USER_DATA/日志红线（T-036 已覆盖 10 码，此处前两条验收补测）
# --------------------------------------------------------------------------- #
async def test_evil_double_ext_accepted_by_last_ext_uuid_filepath(
    db_conn, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr("app.config.settings.data_dir", tmp_path / "files")
    kb = await kbs_service.create_kb("双扩展库", None)

    doc = await kbs_service.create_pdf_doc(kb["kb_id"], _mini_pdf(), "../../evil.exe.pdf")
    assert doc["doc_id"] > 0
    row = await db.q_one(
        "SELECT title, file_path FROM knowledge_doc WHERE id = :did AND user_id = :user_id",
        {"did": doc["doc_id"]},
    )
    assert row["title"] == "evil.exe.pdf"  # 按最后扩展 .pdf 判：接受且不降级
    assert row["file_path"].endswith(".pdf")
    assert "evil" not in row["file_path"]  # uuid 化文件名不暴露用户可控名
    assert ".." not in row["file_path"]
    physical = resolve(row["file_path"])
    assert physical.exists()


async def test_white_list_not_bypassed_by_magic(db_conn, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.config.settings.data_dir", tmp_path / "files")
    kb = await kbs_service.create_kb("白名单库", None)

    with pytest.raises(AppError) as ei:
        await kbs_service.create_pdf_doc(kb["kb_id"], b"%PDF-1.4 not really", "x.exe")
    assert ei.value.code.name == "UNSUPPORTED_FILE_TYPE"  # 内容嗅探骗不过白名单

    with pytest.raises(AppError) as ei2:
        await kbs_service.create_pdf_doc(kb["kb_id"], b"MZ\xe0\x00\x01", "y.pdf")
    assert ei2.value.code.name == "UNSUPPORTED_FILE_TYPE"  # 魔数双检兜住伪装 pdf


async def test_expand_user_content_wrapped_and_no_body_in_logs(
    db_conn, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    import app.jobs.tasks.expand_doc as expand_task

    captured: dict[str, Any] = {}

    class CaptureTransport:
        async def complete(
            self, messages: list[Any], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
        ) -> TransportResult:
            captured["messages"] = messages
            return TransportResult(
                text=json.dumps(
                    {
                        "docs": [{"title": "d", "content": "c"}],
                        "kp_list": [
                            {
                                "kp_title": "kp1",
                                "summary": "s",
                                "lp_list": [{"lp_title": "l1", "est_minutes": 3}],
                            }
                        ],
                    }
                ),
                tokens_in=1,
                tokens_out=1,
            )

        def stream(self, messages: list[Any], *, first_byte_timeout: float) -> Any:
            raise LLMUnavailable("unused")

    monkeypatch.setattr(llm_mod, "_transport_override", CaptureTransport(), raising=False)
    monkeypatch.setattr("app.config.settings.data_dir", tmp_path / "files")

    kb = await kbs_service.create_kb("包裹库", None)
    await kbs_service.create_note_doc(kb["kb_id"], "独一无三的正文标记串ZZZ")
    jid2, _ = await expand_task.enqueue_expand(kb["kb_id"])
    with caplog.at_level(logging.DEBUG):
        await expand_task.handle(jid2, {"kb_id": kb["kb_id"]})

    msgs = captured["messages"]
    user_text = "\n".join(str(m.get("content", "")) for m in msgs if m.get("role") == "user")
    assert _wrap_open_marker() in user_text

    blob = "\n".join(str(r.message) for r in caplog.records) + (caplog.text or "")
    assert "独一无三的正文标记串ZZZ" not in blob, "正文串不得进入日志"  # 无正文/密钥入日志


def _wrap_open_marker() -> str:
    from app.ai_core.templates import wrap_user_data

    probe = wrap_user_data("x")
    return probe.split("x")[0]
