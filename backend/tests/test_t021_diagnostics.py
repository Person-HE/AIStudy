"""T-021 诊断 service+路由 —— 验收测试（02-ding-domain.md T-021 验收五条+分支）。

线格式断言走真 SSE 流（TestClient stream），AI 走注入 ScriptedTransport（不落真网络）。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from tests.conftest import UNREACHABLE

Q_TEXT = '{"kind":"question","question":"你目前是什么基础？","test":[]}'
READY_TEXT = json.dumps(
    {
        "kind": "test_ready",
        "question": "好的，给你出两道小题：",
        "test": [
            {"qid": "t1", "stem": "1+1=?", "options": ["1", "2", "3"]},
            {"qid": "t2", "stem": "2*3=?", "options": ["5", "6", "7"]},
        ],
    },
    ensure_ascii=False,
)
LEVEL_TEXT = '{"level_assess":"入门水平","score":0.3,"advice":"从基础概念开始"}'


class ScriptedTransport:
    """按调用顺序吐脚本回复；记录每次收到的 messages 供断言。"""

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.calls: list[list[dict[str, str]]] = []

    async def complete(self, messages, *, timeout, json_mode=False, max_tokens: int | None = None) -> TransportResult:
        self.calls.append(messages)
        assert self.replies, "AI 调用次数超出脚本"
        return TransportResult(text=self.replies.pop(0))

    async def stream(self, messages, *, first_byte_timeout):  # pragma: no cover
        raise AssertionError("T-021 决策点①走非流式结构化调用")
        yield ""


@pytest.fixture()
def blank_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """临时库真启 app（迁移+建号）；不注入 transport 的裸 client。"""
    db_path = tmp_path / "t021.db"
    monkeypatch.setattr(main_mod, "DB_PATH", db_path)
    with TestClient(main_mod.app) as c:
        yield c
    set_transport(UNREACHABLE)
    reset_circuit()


def _client_with(blank_client: TestClient, replies: list[str]) -> ScriptedTransport:
    fake = ScriptedTransport(replies)
    set_transport(fake)
    return fake


def _sse_frames(resp) -> list[dict]:
    """解析 SSE 响应为 [{event, data}] 列表。"""
    frames = []
    buf = ""
    for line in resp.iter_lines():
        if not line:
            if buf.strip():
                ev, data = "", ""
                for f in buf.split("\n"):
                    if f.startswith("event:"):
                        ev = f[6:].strip()
                    elif f.startswith("data:"):
                        data = f[5:].strip()
                frames.append({"event": ev, "data": json.loads(data) if data else {}})
            buf = ""
            continue
        buf += line + "\n"
    return frames


async def _conv_rows(sid: str) -> list[dict]:
    return await db.q(
        "SELECT role, content, ref_id FROM ai_conversation "
        "WHERE session_id=:sid AND user_id=:user_id ORDER BY id",
        {"sid": sid},
    )


# ---------- 验收 1：goal_text 空/纯空白→400 #6；非空→201 带 first_question ----------

def test_start_empty_goal_400(blank_client):
    r = blank_client.post("/api/v1/diagnostics", json={"goal_text": "   "})
    assert r.status_code == 400
    assert r.json()["code"] == "DIAGNOSIS_INPUT_INSUFFICIENT"


def test_start_ok_201_with_first_question(blank_client):
    fake = _client_with(blank_client, [Q_TEXT])
    r = blank_client.post("/api/v1/diagnostics", json={"goal_text": "我想学机器学习"})
    assert r.status_code == 201
    body = r.json()
    assert set(body) == {"session_id", "first_question"}
    assert body["first_question"] == "你目前是什么基础？"
    # 会话两行落库：user=goal_text 起点 + ai=决策 JSON（ref_id=0 会话期占位）
    rows = blank_client.portal.call(_conv_rows, body["session_id"])
    assert [x["role"] for x in rows] == ["user", "ai"]
    assert rows[0]["content"] == "我想学机器学习"
    assert json.loads(rows[1]["content"])["kind"] == "question"
    assert all(x["ref_id"] == 0 for x in rows)
    # USER_DATA 包裹后目标原文进入 LLM user 消息（security §6）
    assert "我想学机器学习" in fake.calls[0][-1]["content"]


# ---------- 验收 2：模糊目标→turns 追问（kind=question），不产生 goal/path ----------

def test_turn_vague_returns_question_and_no_goal(blank_client):
    _client_with(blank_client, [Q_TEXT, Q_TEXT])
    sid = blank_client.post(
        "/api/v1/diagnostics", json={"goal_text": "我想学点东西"}
    ).json()["session_id"]
    with blank_client.stream(
        "POST", f"/api/v1/diagnostics/{sid}/turns", json={"content": "随便学点"}
    ) as resp:
        assert resp.status_code == 200
        frames = _sse_frames(resp)
    assert frames[-1]["event"] == "done"
    assert frames[-1]["data"]["kind"] == "question"
    assert "".join(f["data"].get("t", "") for f in frames if f["event"] == "token") == "你目前是什么基础？"
    goals = blank_client.portal.call(
        lambda: db.q("SELECT id FROM goal WHERE user_id=:user_id", {})
    )
    paths = blank_client.portal.call(
        lambda: db.q("SELECT id FROM learning_path WHERE user_id=:user_id", {})
    )
    assert goals == [] and paths == []  # AC-003-2：追问澄清阶段不生成路线


# ---------- 验收 3：澄清充分→done kind=test_ready 附 ≤10 题 ----------

def test_turn_sufficient_returns_test_ready(blank_client):
    _client_with(blank_client, [Q_TEXT, READY_TEXT])
    sid = blank_client.post(
        "/api/v1/diagnostics", json={"goal_text": "学 Python 数据分析"}
    ).json()["session_id"]
    with blank_client.stream(
        "POST", f"/api/v1/diagnostics/{sid}/turns", json={"content": "零基础，会点 Excel"}
    ) as resp:
        frames = _sse_frames(resp)
    done = frames[-1]["data"]
    assert done["kind"] == "test_ready"
    assert len(done["test"]) == 2
    assert {"qid", "stem", "options"} == set(done["test"][0].keys())


def test_test_ready_caps_at_10_questions(blank_client):
    many = {
        "kind": "test_ready",
        "question": "出题了",
        "test": [
            {"qid": f"t{i}", "stem": f"题{i}", "options": ["a", "b"]} for i in range(12)
        ],
    }
    _client_with(blank_client, [Q_TEXT, json.dumps(many, ensure_ascii=False)])
    sid = blank_client.post(
        "/api/v1/diagnostics", json={"goal_text": "学统计"}
    ).json()["session_id"]
    with blank_client.stream(
        "POST", f"/api/v1/diagnostics/{sid}/turns", json={"content": "有点基础"}
    ) as resp:
        done = _sse_frames(resp)[-1]["data"]
    assert len(done["test"]) == 10  # 契约 §2 ≤10 题硬卫


def test_turn_unknown_session_sse_error(blank_client):
    _client_with(blank_client, [])
    with blank_client.stream(
        "POST", "/api/v1/diagnostics/no-such-sess/turns", json={"content": "hello"}
    ) as resp:
        frames = _sse_frames(resp)
    assert frames[0]["event"] == "error"
    assert frames[0]["data"]["code"] == "RESOURCE_NOT_FOUND"


# ---------- 验收 4：未 test_ready 就 complete→409 #7 ----------

def test_complete_before_ready_409(blank_client):
    _client_with(blank_client, [Q_TEXT, Q_TEXT])
    sid = blank_client.post(
        "/api/v1/diagnostics", json={"goal_text": "学点东西"}
    ).json()["session_id"]
    blank_client.post(f"/api/v1/diagnostics/{sid}/turns", json={"content": "不知道"})
    r = blank_client.post(
        f"/api/v1/diagnostics/{sid}/complete",
        json={"test_answers": [{"qid": "t1", "answer": "2"}]},
    )
    assert r.status_code == 409
    assert r.json()["code"] == "DIAGNOSIS_NOT_READY"


# ---------- 验收 5：GET latest 无记录→404 #8 ----------

def test_latest_none_404(blank_client):
    r = blank_client.get("/api/v1/diagnostics/latest")
    assert r.status_code == 404
    assert r.json()["code"] == "DIAGNOSTIC_NOT_FOUND"
