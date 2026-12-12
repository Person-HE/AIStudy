"""T-029 定域异常分支单测·诊断面（02-ding-domain.md T-029 规则 1/2/6）。

AC 编号-内容严格按 acceptance-criteria 原文（B23.1）：
- AC-003-1：goal_text→对话→测试→complete 产出 diagnostic_result（三字段齐全）集成测试。
- AC-003-2：模糊目标→追问轮次≥1、不产生 goal/path；空/纯空白→400 #6 不建会话。
覆盖码（规则 6，本文件负责）：#6 #7 #8 #21 #23。TestClient+临时库，AI 走注入 transport。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core import llm
from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import LLMUnavailable, TransportResult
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
GARBAGE_TEXT = "抱歉，我不太确定该怎么回答。"  # 非 JSON→结构化校验必失败


class RepeatTransport:
    """按序回放 replies，耗尽后重复最后一条；记录每次 messages。"""

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.calls: list[list[dict[str, str]]] = []

    async def complete(self, messages, *, timeout, json_mode=False, max_tokens: int | None = None) -> TransportResult:
        self.calls.append(list(messages))
        text = self.replies[min(len(self.calls) - 1, len(self.replies) - 1)]
        return TransportResult(text=text, tokens_in=1, tokens_out=1)

    async def stream(self, messages, *, first_byte_timeout):  # pragma: no cover
        raise AssertionError("定域决策点①②走非流式结构化调用")
        yield ""


class UnavailableTransport:
    async def complete(self, messages, *, timeout, json_mode=False, max_tokens: int | None = None):
        raise LLMUnavailable("模拟网络不可达")

    async def stream(self, messages, *, first_byte_timeout):  # pragma: no cover
        raise AssertionError("不对流")
        yield ""


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """临时库真启 app；每例独立，setup/teardown 复位 transport 与熔断。"""
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t029_diag.db")
    reset_circuit()
    with TestClient(main_mod.app) as c:
        yield c
    set_transport(UNREACHABLE)
    reset_circuit()


def _sse_frames(resp) -> list[dict]:
    frames: list[dict] = []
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


def _start(client: TestClient, goal_text: str) -> str:
    r = client.post("/api/v1/diagnostics", json={"goal_text": goal_text})
    assert r.status_code == 201, r.text
    return r.json()["session_id"]


def _count(client: TestClient, table: str) -> int:
    rows = client.portal.call(db.admin_q, f"SELECT COUNT(*) AS n FROM {table} WHERE user_id = 1", ())
    return rows[0]["n"]


def _to_ready(client: TestClient) -> str:
    """走到 test_ready 的会话（start 追问 + 一轮出题）。"""
    sid = _start(client, "学 Python 数据分析")
    with client.stream(
        "POST", f"/api/v1/diagnostics/{sid}/turns", json={"content": "零基础，会点 Excel"}
    ) as resp:
        done = _sse_frames(resp)[-1]["data"]
    assert done["kind"] == "test_ready"
    return sid


# --------------------------------------------------------------------------- #
# 规则 1（AC-003-1）：正常诊断金路集成——三字段齐全落库可查
# --------------------------------------------------------------------------- #
def test_ac003_1_gold_path_produces_full_result(client: TestClient):
    set_transport(RepeatTransport([Q_TEXT, READY_TEXT, LEVEL_TEXT]))
    sid = _to_ready(client)
    r = client.post(
        f"/api/v1/diagnostics/{sid}/complete",
        json={"test_answers": [{"qid": "t1", "answer": "2"}, {"qid": "t2", "answer": "6"}]},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"diagnostic_id", "level_assess", "score", "advice"}
    assert body["level_assess"] == "入门水平" and body["advice"]
    assert 0 <= body["score"] <= 1  # B4：score 锁 0..1

    rows = client.portal.call(
        db.admin_q,
        "SELECT level_assess, score, advice, goal_text FROM diagnostic_result WHERE id = ?",
        (body["diagnostic_id"],),
    )
    assert len(rows) == 1
    assert rows[0]["level_assess"] and rows[0]["advice"] and rows[0]["goal_text"]

    latest = client.get("/api/v1/diagnostics/latest")
    assert latest.status_code == 200  # #8 反面：有记录即 200
    assert latest.json()["diagnostic_id"] == body["diagnostic_id"]


# --------------------------------------------------------------------------- #
# 规则 2（AC-003-2）：模糊目标→追问≥1 且不产生 goal/path；空输入→#6 不建会话
# --------------------------------------------------------------------------- #
def test_ac003_2_vague_goal_followup_only_no_goal_or_path(client: TestClient):
    set_transport(RepeatTransport([Q_TEXT]))
    sid = _start(client, "我想学点东西")
    for i in range(2):  # 两轮模糊回答→两轮追问（轮次≥1）
        with client.stream(
            "POST", f"/api/v1/diagnostics/{sid}/turns", json={"content": "嗯……不知道"}
        ) as resp:
            done = _sse_frames(resp)[-1]["data"]
        assert done["kind"] == "question"

    conv = client.portal.call(
        db.admin_q,
        "SELECT role FROM ai_conversation WHERE session_id = ? ORDER BY id",
        (sid,),
    )
    assert sum(1 for c in conv if c["role"] == "ai") >= 2  # 首问+追问，追问轮次≥1
    assert _count(client, "goal") == 0
    assert _count(client, "learning_path") == 0


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_start_blank_input_400_code6_no_session_created(client: TestClient, blank: str):
    set_transport(RepeatTransport([Q_TEXT]))
    r = client.post("/api/v1/diagnostics", json={"goal_text": blank})
    assert r.status_code == 400
    assert r.json()["code"] == "DIAGNOSIS_INPUT_INSUFFICIENT"  # #6
    # 不建会话：ai_conversation 全表 0 行
    assert _count(client, "ai_conversation") == 0


# --------------------------------------------------------------------------- #
# 规则 6 码面：#7 未 test_ready 即 complete；#8 latest 无记录
# --------------------------------------------------------------------------- #
def test_complete_before_ready_409_code7(client: TestClient):
    set_transport(RepeatTransport([Q_TEXT]))
    sid = _start(client, "学点东西")
    r = client.post(
        f"/api/v1/diagnostics/{sid}/complete",
        json={"test_answers": [{"qid": "t1", "answer": "2"}]},
    )
    assert r.status_code == 409
    assert r.json()["code"] == "DIAGNOSIS_NOT_READY"  # #7
    assert _count(client, "diagnostic_result") == 0


def test_latest_no_record_404_code8(client: TestClient):
    r = client.get("/api/v1/diagnostics/latest")
    assert r.status_code == 404
    assert r.json()["code"] == "DIAGNOSTIC_NOT_FOUND"  # #8


# --------------------------------------------------------------------------- #
# 规则 6 码面：#21 AI 不可达（发起即 503，无业务数据）；#23 schema 两次仍坏（不落业务数据）
# --------------------------------------------------------------------------- #
def test_ai_unavailable_start_503_code21(client: TestClient):
    set_transport(UnavailableTransport())
    r = client.post("/api/v1/diagnostics", json={"goal_text": "想学吉他"})
    assert r.status_code == 503
    body = r.json()
    assert body["code"] == "AI_UNAVAILABLE"  # #21
    assert body["message"] == "AI 暂不可用，本地已学内容仍可查看"
    assert _count(client, "diagnostic_result") == 0


def test_ai_output_invalid_start_502_code23_no_business_row(client: TestClient):
    fake = RepeatTransport([GARBAGE_TEXT])
    set_transport(fake)
    r = client.post("/api/v1/diagnostics", json={"goal_text": "想学吉他"})
    assert r.status_code == 502
    assert r.json()["code"] == "AI_OUTPUT_INVALID"  # #23
    assert len(fake.calls) == 2  # 结构化失败重试 1 次（重新取文本）
    assert _count(client, "diagnostic_result") == 0


def test_complete_assessment_invalid_keeps_dialogue_no_result(client: TestClient):
    # 走到 test_ready 后决策点②输出坏→#23；诊断结果不落，对话保留可续
    set_transport(RepeatTransport([Q_TEXT, READY_TEXT, GARBAGE_TEXT]))
    sid = _to_ready(client)
    r = client.post(
        f"/api/v1/diagnostics/{sid}/complete",
        json={"test_answers": [{"qid": "t1", "answer": "2"}]},
    )
    assert r.status_code == 502 and r.json()["code"] == "AI_OUTPUT_INVALID"  # #23
    assert _count(client, "diagnostic_result") == 0
    conv = client.portal.call(
        db.admin_q,
        "SELECT COUNT(*) AS n FROM ai_conversation WHERE session_id = ?",
        (sid,),
    )
    assert conv[0]["n"] >= 4  # user/ai 对话行保留（会话不销毁）
