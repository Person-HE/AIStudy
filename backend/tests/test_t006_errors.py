"""T-006 错误框架与 50 码注册 —— 验收测试。

覆盖 01-scaffold.md T-006 验收：
- 50 码全注册、与 error-handling §2 表 1~50 一一对应（脚本比对设计原文）
- 任意 AppError 响应格式与 §1 一致（{code,message,details}）
- 5xx 不含 traceback 文本
- /api 未匹配 404 → 统一格式（T-001 遗留复验）
- 前端镜像表与后端注册表一致
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.error_codes import ALL_CODES, ErrorCode, check_registry_continuous
from app.core.errors import AppError, register_handlers

DESIGN_MD = Path(__file__).resolve().parents[2] / ".dd" / "design" / "error-handling.md"
FRONTEND_TS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "services" / "errors.ts"


def _parse_design_table() -> list[tuple[int, str, int | None, str]]:
    rows = []
    for line in DESIGN_MD.read_text(encoding="utf-8").splitlines():
        parts = line.split("|")
        if len(parts) != 8:
            continue
        seq_cell = parts[1].strip()
        if not seq_cell.isdigit():
            continue
        name = parts[2].strip()
        http_cell = parts[3].strip()
        if not re.fullmatch(r"[A-Z_]+", name):
            continue
        http = None if http_cell.startswith("—") else int(http_cell)
        msg = parts[5].strip()
        rows.append((int(seq_cell), name, http, msg))
    return rows


def test_design_table_itself_parses_50() -> None:
    rows = _parse_design_table()
    assert len(rows) == 51, "§2 总表应恰 51 行（解析失败=表格式漂移）"


def test_registry_one_to_one_with_design() -> None:
    rows = _parse_design_table()
    assert [r[0] for r in rows] == list(range(1, 52))  # 序号 1~51 连续
    assert len(ALL_CODES) == 51
    for seq, name, http, msg in rows:
        code = ErrorCode[name]  # 未知码=没注册，直接 KeyError
        assert code.seq == seq
        assert code.http_status == http, name
        # 设计文案可能带括注（如"（AC-010-2）"），注册表存可展示基干文案=原文前缀
        assert code.message == msg or msg.startswith(code.message), (name, msg, code.message)


def test_continuity_check_passes() -> None:
    check_registry_continuous()


def test_unknown_code_guard() -> None:
    with pytest.raises(KeyError):
        AppError("SOME_PRIVATE_CODE")


def _build_test_app() -> FastAPI:
    app = FastAPI()
    register_handlers(app)

    class Body(BaseModel):
        nickname: str

    @app.post("/api/v1/echo")
    async def echo(b: Body):  # pragma: no cover - 测试路由
        return b

    @app.get("/api/v1/boom")
    async def boom():  # pragma: no cover - 测试路由
        raise ZeroDivisionError("secret internals")

    @app.get("/api/v1/custom")
    async def custom():  # pragma: no cover - 测试路由
        raise AppError(ErrorCode.SETTING_KEY_LOCKED, details={"key": "idle_ms"})

    return app


def test_apperror_response_format_and_status() -> None:
    client = TestClient(_build_test_app())
    r = client.get("/api/v1/custom")
    assert r.status_code == 400
    assert set(r.json()) == {"code", "message", "details"}
    assert r.json()["code"] == "SETTING_KEY_LOCKED"
    assert r.json()["message"] == "该参数不可修改"
    assert r.json()["details"] == {"key": "idle_ms"}


def test_api_404_uses_unified_format() -> None:
    # T-001 遗留复验：/api/* 404 走统一错误格式
    client = TestClient(_build_test_app())
    r = client.get("/api/v1/nonexistent")
    assert r.status_code == 404
    body = r.json()
    assert set(body) == {"code", "message", "details"}
    assert body["code"] == "RESOURCE_NOT_FOUND"


def test_validation_error_unified() -> None:
    client = TestClient(_build_test_app())
    r = client.post("/api/v1/echo", json={})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert "field" in body["details"]


def test_5xx_no_traceback_leak() -> None:
    client = TestClient(_build_test_app(), raise_server_exceptions=False)
    r = client.get("/api/v1/boom")
    assert r.status_code == 500
    body = r.json()
    assert body["code"] == "INTERNAL_ERROR"
    assert body["message"] == "出错了，请重试；已记录"
    text = r.text
    assert "Traceback" not in text and "ZeroDivisionError" not in text and "secret internals" not in text


def test_sse_error_event_reuses_code_table() -> None:
    err = AppError(ErrorCode.OUT_OF_KB_SCOPE, details={"suggestions": ["换个库问"]})
    event = err.to_sse_event()
    assert event.startswith("event: error\ndata: ")
    import json

    payload = json.loads(event.split("data: ", 1)[1].strip())
    assert payload["code"] == "OUT_OF_KB_SCOPE"
    assert payload["message"] == "超出当前知识库范围，可建议切换/新建知识库"


def test_frontend_mirror_matches_backend() -> None:
    ts = FRONTEND_TS.read_text(encoding="utf-8")
    pairs = dict(re.findall(r'^\s*([A-Z_]+): "([^"]+)",', ts, re.M))
    assert len(pairs) == 51, f"前端镜像应 51 码，实际 {len(pairs)}"
    for code in ALL_CODES:
        assert code.name in pairs, code.name
        assert pairs[code.name] == code.message, code.name


def test_network_offline_is_frontend_local() -> None:
    assert ErrorCode.NETWORK_OFFLINE.http_status is None  # 不出网（T-006 规则 5）
    assert ErrorCode.OUT_OF_KB_SCOPE.http_status is None   # SSE 通道


# ---------- 域末 L2 审计修正复验：details/堆栈先落 JSON 日志再响应 ----------

def _read_log_records(tmp_path: Path) -> list[dict]:
    import json

    files = sorted((tmp_path / "logs").glob("app-*.log"))
    assert files, "错误响应未产生任何 JSON 日志文件"
    records = []
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(json.loads(line))
    return records


def test_apperror_details_persisted_to_json_log(tmp_path: Path) -> None:
    from app.core import logging as app_logging

    app_logging.set_log_dir(tmp_path)
    client = TestClient(_build_test_app())
    r = client.get("/api/v1/custom")
    assert r.status_code == 400
    rec = [x for x in _read_log_records(tmp_path) if x["code"] == "SETTING_KEY_LOCKED"]
    assert len(rec) == 1
    assert rec[0]["level"] == "error"
    assert rec[0]["details"]["path"] == "/api/v1/custom"
    assert rec[0]["details"]["details"] == {"key": "idle_ms"}  # 内部原因进日志（§1 原则 2）


def test_unhandled_traceback_persisted_but_not_in_response(tmp_path: Path) -> None:
    from app.core import logging as app_logging

    app_logging.set_log_dir(tmp_path)
    client = TestClient(_build_test_app(), raise_server_exceptions=False)
    r = client.get("/api/v1/boom")
    assert r.status_code == 500 and "secret internals" not in r.text
    rec = [x for x in _read_log_records(tmp_path) if x["code"] == "INTERNAL_ERROR"]
    assert rec, "兜底异常未落结构化日志"
    blob = str(rec)
    assert "ZeroDivisionError" in blob and "secret internals" in blob  # 堆栈只进日志
