"""T-022 诊断落库与决策点② —— 验收测试（02-ding-domain.md T-022 验收四条）。

覆盖：超长对话截断落库（hash+尾部）、complete 中途抛错事务回滚、二次 complete 幂等、
决策点② schema 失败→502 #23 且 0 行残留对话保留；另核 schema 面（无 status/index）。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import reset_circuit, set_transport
from app.core import db
from tests.test_t021_diagnostics import (
    Q_TEXT,
    READY_TEXT,
    ScriptedTransport,
    _conv_rows,
    _sse_frames,
)
from tests.conftest import UNREACHABLE

LEVEL_TEXT = '{"level_assess":"入门水平","score":0.3,"advice":"从基础概念开始"}'
BAD_LEVEL_TEXT = '{"level_assess":"入门水平","score":42.0,"advice":"越界分数"}'  # score∉0..1


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "t022.db"
    monkeypatch.setattr(main_mod, "DB_PATH", db_path)
    with TestClient(main_mod.app, raise_server_exceptions=False) as c:
        yield c
    set_transport(UNREACHABLE)
    reset_circuit()


def _to_ready(client: TestClient) -> tuple[str, ScriptedTransport]:
    """走完出题阶段：start(Q)→turn(READY)。返回 (session_id, transport)。"""
    fake = ScriptedTransport([Q_TEXT, READY_TEXT])
    set_transport(fake)
    sid = client.post("/api/v1/diagnostics", json={"goal_text": "学 Python"}).json()["session_id"]
    with client.stream(
        "POST", f"/api/v1/diagnostics/{sid}/turns", json={"content": "零基础，会点 Excel"}
    ) as resp:
        done = _sse_frames(resp)[-1]["data"]
    assert done["kind"] == "test_ready"
    return sid, fake


def _post_complete(client: TestClient, sid: str):
    return client.post(
        f"/api/v1/diagnostics/{sid}/complete",
        json={"test_answers": [{"qid": "t1", "answer": "2"}, {"qid": "t2", "answer": "6"}]},
    )


# ---------- 验收 1：10000 字对话截断落库无异常（hash+尾部） ----------

def test_long_content_truncated_hash_tail():
    from app.modules.diagnostics.service import _store_content, CONTENT_MAX

    text = "长" * 10000
    stored = _store_content(text)
    assert len(stored) <= CONTENT_MAX
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert f"sha256={digest}" in stored and stored.endswith("长" * 1500)
    short = "刚好不截" * 10
    assert _store_content(short) == short


def test_long_ai_decision_row_persisted_truncated(client: TestClient):
    """AI 出题决策 JSON 超 2000（大题干）→ 落库行截断且可解析头部，会话链不断。"""
    big = {
        "kind": "test_ready",
        "question": "题来了",
        "test": [{"qid": "t1", "stem": "题面" * 1500, "options": ["对", "错"]}],
    }
    fake = ScriptedTransport([Q_TEXT, json.dumps(big, ensure_ascii=False)])
    set_transport(fake)
    sid = client.post("/api/v1/diagnostics", json={"goal_text": "学历史"}).json()["session_id"]
    with client.stream(
        "POST", f"/api/v1/diagnostics/{sid}/turns", json={"content": "有一点基础"}
    ) as resp:
        done = _sse_frames(resp)[-1]["data"]
    assert done["kind"] == "test_ready"
    rows = client.portal.call(_conv_rows, sid)
    ai_row = [r for r in rows if r["role"] == "ai"][-1]
    assert len(ai_row["content"]) <= 2000 and "sha256=" in ai_row["content"]


# ---------- 验收 2：complete 中途抛错→无 diagnostic_result 行、ref_id 仍 0（回滚） ----------

def test_complete_mid_transaction_error_rolls_back(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    sid, fake = _to_ready(client)
    fake.replies.append(LEVEL_TEXT)
    orig_execute = db.execute

    async def flaky(sql, params=None):
        if "UPDATE ai_conversation" in sql:  # 模拟绑定步中途炸（插入已写、未提交）
            raise RuntimeError("mid-tx boom")
        return await orig_execute(sql, params)

    monkeypatch.setattr(db, "execute", flaky)
    r = _post_complete(client, sid)
    monkeypatch.undo()
    assert r.status_code == 500 and r.json()["code"] == "INTERNAL_ERROR"
    rows = client.portal.call(
        lambda: db.q("SELECT id FROM diagnostic_result WHERE user_id=:user_id", {})
    )
    assert rows == []  # 同事务插入回滚，0 行残留
    conv = client.portal.call(_conv_rows, sid)
    assert all(x["ref_id"] == 0 for x in conv)  # ref_id 仍 0，可重试 complete


# ---------- 验收 3：二次 complete 幂等返回已存在结果（200，不新建行） ----------

def test_complete_idempotent_second_call(client: TestClient):
    sid, fake = _to_ready(client)
    fake.replies.append(LEVEL_TEXT)
    r1 = _post_complete(client, sid)
    assert r1.status_code == 200
    body = r1.json()
    assert set(body) == {"diagnostic_id", "level_assess", "score", "advice"}
    assert body["score"] == pytest.approx(0.3)
    calls_after_first = len(fake.calls)
    r2 = _post_complete(client, sid)  # 二次 complete：幂等 200，不再调 AI
    assert r2.status_code == 200
    assert r2.json() == body
    assert len(fake.calls) == calls_after_first
    n = client.portal.call(
        lambda: db.scalar("SELECT COUNT(*) FROM diagnostic_result WHERE user_id=:user_id", {})
    )
    assert n == 1  # 不新建行
    # 完成态=ref_id>0 绑定；latest 同步可见 created_at
    conv = client.portal.call(_conv_rows, sid)
    assert {x["ref_id"] for x in conv} == {body["diagnostic_id"]}
    latest = client.get("/api/v1/diagnostics/latest")
    assert latest.status_code == 200
    assert latest.json()["diagnostic_id"] == body["diagnostic_id"]
    assert "created_at" in latest.json()


# ---------- 验收 4：决策点② schema 失败重试仍坏→502 #23 且 0 行残留、对话保留 ----------

def test_level_assessment_invalid_schema_502_no_rows(client: TestClient):
    sid, fake = _to_ready(client)
    fake.replies.extend([BAD_LEVEL_TEXT, BAD_LEVEL_TEXT])  # 重试 1 次仍越界
    r = _post_complete(client, sid)
    assert r.status_code == 502
    assert r.json()["code"] == "AI_OUTPUT_INVALID"
    rows = client.portal.call(
        lambda: db.q("SELECT id FROM diagnostic_result WHERE user_id=:user_id", {})
    )
    assert rows == []  # 不落业务数据（constitution 二.3）
    conv = client.portal.call(_conv_rows, sid)
    assert len(conv) == 4 and all(x["ref_id"] == 0 for x in conv)  # 对话保留可重试


# ---------- schema 面：diagnostic_result 严格按 domain-model §2（无 status/index） ----------

def test_diagnostic_result_columns_exact(client: TestClient):
    cols = client.portal.call(
        lambda: db.admin_q("PRAGMA table_info(diagnostic_result)")
    )
    names = {c["name"] for c in cols}
    assert names == {
        "id", "user_id", "goal_text", "dialogue", "test_answers",
        "level_assess", "score", "advice", "created_at", "deleted_at",
    }  # B4 修正：无 status/无 index 列/无 final_score
