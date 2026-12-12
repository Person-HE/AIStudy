"""T-033 AI 扩写任务单测（03-knowledge-domain.md T-033 验收 4 条）。

- AI 返回 0 KP → handle 抛 #17 EXPAND_NO_POINT、事务回滚 0 行残留（doc/kp/lp 计数）。
- 同库重复 expand 排队 → 409 #47（API 面 TestClient）；enqueue_expand 复用原 job_id
  （parse 自动接续同函数不抛 409——唯一逻辑两消费方）。
- 产出 KP+LP 树挂该库、doc(type=ai_generated, ready)、est_minutes∈[3,10]（clamp）。
- 输入面：ready 拼接截 4000 字 + USER_DATA 包裹（fake transport 记录 messages）；
  ai_call_log purpose=expand 落库（T-007 红线二.4）。
- 幂等：重试/接续时先清本库上轮 ai_generated 半截（规则 5）。
- AI transport 注入（set_transport——诊断/拆解同型测试桩，合法）。
"""
from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.jobs.tasks.expand_doc as expand_task
import app.main as main_mod
from app.ai_core import llm as llm_mod
from app.ai_core.schemas import LLMUnavailable, TransportResult
from app.core import db
from app.core.errors import AppError
from app.modules.kbs import service as kbs_service
from tests.conftest import UNREACHABLE


class RecordingTransport:
    """记录 complete 消息的假 transport（expand 非流式）。"""

    def __init__(self, payload: str) -> None:
        self.payload = payload
        self.messages: list[Any] = []

    async def complete(
        self, messages: list[Any], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        self.messages.append(messages)
        return TransportResult(text=self.payload, tokens_in=10, tokens_out=5)

    def stream(self, messages: list[Any], *, first_byte_timeout: float) -> Any:
        raise LLMUnavailable("stream 未在本测试路径使用")


def _expand_payload(kp_count: int = 2, lp_per: int = 2) -> str:
    kp_list = [
        {
            "kp_title": f"知识点{i}",
            "summary": f"摘要{i}",
            "lp_list": [{"lp_title": f"小点{i}-{j}", "est_minutes": 5} for j in range(1, lp_per + 1)],
        }
        for i in range(1, kp_count + 1)
    ]
    return json.dumps(
        {"docs": [{"title": "扩写文档", "content": "扩写正文"}], "kp_list": kp_list},
        ensure_ascii=False,
    )


@pytest.fixture()
def mock_llm(monkeypatch: pytest.MonkeyPatch):
    def _install(payload: str) -> RecordingTransport:
        t = RecordingTransport(payload)
        monkeypatch.setattr(llm_mod, "_transport_override", t, raising=False)
        llm_mod.reset_circuit()
        return t

    yield _install
    llm_mod.set_transport(UNREACHABLE)
    llm_mod.reset_circuit()


# --------------------------------------------------------------------------- #
# 服务/任务层（db_conn）
# --------------------------------------------------------------------------- #
async def test_expand_persists_tree(db_conn, mock_llm):
    t = mock_llm(_expand_payload(kp_count=2, lp_per=2))
    kb = await kbs_service.create_kb("扩写库", None)
    await db.execute(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
        "VALUES (:user_id, :kb, 'note', '源笔记', '梯度下降与反向传播要点', 'ready', '2026-01-01T00:00:00Z')",
        {"kb": kb["kb_id"]},
    )
    job_id, created = await expand_task.enqueue_expand(kb["kb_id"])
    assert not created and job_id > 0  # 首次入队 existed=False
    await expand_task.handle(job_id, {"kb_id": kb["kb_id"]})

    doc = await db.q_one(
        "SELECT type, status, title, content FROM knowledge_doc "
        "WHERE kb_id = :kb AND type = 'ai_generated' AND user_id = :user_id",
        {"kb": kb["kb_id"]},
    )
    assert doc["type"] == "ai_generated" and doc["status"] == "ready"
    assert doc["title"] == "扩写文档"

    kps = await db.q(
        "SELECT id, title, summary, order_index FROM knowledge_point "
        "WHERE kb_id = :kb AND user_id = :user_id ORDER BY id",
        {"kb": kb["kb_id"]},
    )
    assert len(kps) == 2 and [k["order_index"] for k in kps] == [1, 2]
    lps = await db.q(
        "SELECT lp.kp_id, lp.est_minutes, lp.status, lp.order_index FROM learning_point lp "
        "WHERE lp.kp_id = :kp AND lp.user_id = :user_id ORDER BY lp.id",
        {"kp": kps[0]["id"]},
    )
    assert len(lps) == 2 and [l["est_minutes"] for l in lps] == [5, 5]
    assert all(l["status"] == "未学" for l in lps)

    sent = t.messages[0]
    user_msg = next(m for m in sent if m["role"] == "user")["content"]
    assert "梯度下降与反向传播要点" in user_msg and "扩写库" in user_msg
    assert "<<<USER_DATA>>>" in user_msg
    log = await db.q_one(
        "SELECT purpose, ok FROM ai_call_log WHERE purpose = 'expand' AND user_id = :user_id",
        {},
    )
    assert log is not None and log["ok"] == 1


async def test_expand_zero_kp_code17_and_rollback(db_conn, mock_llm):
    mock_llm(json.dumps({"docs": [], "kp_list": []}, ensure_ascii=False))
    kb = await kbs_service.create_kb("空产库", None)
    await db.execute(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
        "VALUES (:user_id, :kb, 'note', 'n', '内容', 'ready', '2026-01-01T00:00:00Z')",
        {"kb": kb["kb_id"]},
    )
    job_id, _ = await expand_task.enqueue_expand(kb["kb_id"])
    with pytest.raises(AppError) as ei:
        await expand_task.handle(job_id, {"kb_id": kb["kb_id"]})
    assert ei.value.code.name == "EXPAND_NO_POINT"  # #17

    kp_rows = await db.q(
        "SELECT id FROM knowledge_point WHERE kb_id = :kb AND user_id = :user_id",
        {"kb": kb["kb_id"]},
    )
    assert kp_rows == [], "knowledge_point 有残留行（事务回滚失效）"
    lp_rows = await db.q(
        "SELECT lp.id FROM learning_point lp JOIN knowledge_point kp ON lp.kp_id = kp.id "
        "WHERE kp.kb_id = :kb AND lp.user_id = :user_id",
        {"kb": kb["kb_id"]},
    )
    assert lp_rows == [], "learning_point 有残留行（事务回滚失效）"
    ai_docs = await db.q(
        "SELECT id FROM knowledge_doc "
        "WHERE kb_id = :kb AND type = 'ai_generated' AND user_id = :user_id",
        {"kb": kb["kb_id"]},
    )
    assert ai_docs == []  # ai_generated 无残留（预置 note 行不受影响）


async def test_expand_clamp_est_and_empty_library(db_conn, mock_llm):
    payload = json.dumps(
        {
            "docs": [],
            "kp_list": [
                {
                    "kp_title": "k1",
                    "summary": "",
                    "lp_list": [
                        {"lp_title": "a", "est_minutes": 0},
                        {"lp_title": "b", "est_minutes": 99},
                        {"lp_title": "c", "est_minutes": None},
                        {"lp_title": "d", "est_minutes": 7},
                    ],
                },
            ],
        },
        ensure_ascii=False,
    )
    mock_llm(payload)
    kb = await kbs_service.create_kb("钳制库", None)
    await db.execute(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
        "VALUES (:user_id, :kb, 'note', '内容', 'jl 和 dl 的基础', 'ready', '2026-01-01T00:00:00Z')",
        {"kb": kb["kb_id"]},
    )
    job_id, _ = await expand_task.enqueue_expand(kb["kb_id"])
    await expand_task.handle(job_id, {"kb_id": kb["kb_id"]})
    lps = await db.q(
        "SELECT lp.est_minutes FROM learning_point lp "
        "JOIN knowledge_point kp ON lp.kp_id = kp.id "
        "WHERE kp.kb_id = :kb AND lp.user_id = :user_id ORDER BY lp.id",
        {"kb": kb["kb_id"]},
    )
    assert [r["est_minutes"] for r in lps] == [3, 10, 3, 7]  # clamp ∈[3,10]

    empty = await kbs_service.create_kb("空内容库", None)  # 无 ready doc → #17（无可扩写内容）
    eid, _ = await expand_task.enqueue_expand(empty["kb_id"])
    with pytest.raises(AppError) as ei:
        await expand_task.handle(eid, {"kb_id": empty["kb_id"]})
    assert ei.value.code.name == "EXPAND_NO_POINT"


async def test_expand_requery_reuses_expand_job(db_conn):
    kb = await kbs_service.create_kb("防重库", None)
    jid1, existed1 = await expand_task.enqueue_expand(kb["kb_id"])
    assert not existed1  # 首次真实入队
    jid2, existed2 = await expand_task.enqueue_expand(kb["kb_id"])
    assert existed2 and jid2 == jid1  # parse 自动接续同函数：命中复用不阻塞


async def test_expand_idempotent_clears_old_ai_docs(db_conn, mock_llm):
    mock_llm(_expand_payload())
    kb = await kbs_service.create_kb("幂等库", None)
    await db.execute(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
        "VALUES (:user_id, :kb, 'note', '内容', '重试前的 ready 输入', 'ready', '2026-01-01T00:00:00Z')",
        {"kb": kb["kb_id"]},
    )
    doc = await db.q_one(
        "INSERT INTO knowledge_doc (user_id, kb_id, type, title, content, status, created_at) "
        "VALUES (:user_id, :kb, 'ai_generated', '旧扩写半截', 'unfinished', 'failed', :now) RETURNING id",
        {"kb": kb["kb_id"], "now": "2026-01-01T00:00:00Z"},
    )
    jid, _ = await expand_task.enqueue_expand(kb["kb_id"])
    await expand_task.handle(jid, {"kb_id": kb["kb_id"]})

    old = await db.q_one(
        "SELECT deleted_at FROM knowledge_doc WHERE id = :d AND user_id = :user_id",
        {"d": doc["id"]},
    )
    assert old["deleted_at"] is not None  # 上轮 ai_generated 半截被清洗
    fresh = await db.q_one(
        "SELECT COUNT(*) AS n FROM knowledge_doc "
        "WHERE kb_id = :kb AND type = 'ai_generated' AND deleted_at IS NULL AND user_id = :user_id",
        {"kb": kb["kb_id"]},
    )
    assert fresh["n"] == 1


async def test_expand_unknown_kb(db_conn, mock_llm):
    with pytest.raises(AppError) as ei:
        await expand_task.handle(1, {"kb_id": 424242})
    assert ei.value.code.name == "KB_NOT_FOUND"  # #13


# --------------------------------------------------------------------------- #
# 路由契约面（worker patch 掉；expand 任务由 handle 直测覆盖）
# --------------------------------------------------------------------------- #
@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t033.db")
    monkeypatch.setattr(main_mod, "run_worker", _noop_worker)
    with TestClient(main_mod.app) as c:
        yield c


async def _noop_worker(*args: Any, **kwargs: Any) -> None:  # noqa: RUF029
    return None


def test_router_expand_faces(client: TestClient, mock_llm):
    mock_llm(_expand_payload())
    kb = client.post("/api/v1/kbs", json={"name": "扩写契约库"}).json()["kb_id"]
    r = client.post(f"/api/v1/kbs/{kb}/expand", json={"scope": "kb"})
    assert r.status_code == 202 and set(r.json()) == {"job_id"}

    r = client.post(f"/api/v1/kbs/{kb}/expand", json={"scope": "kb", "focus": "只讲基础"})
    assert r.status_code == 409 and r.json()["code"] == "EXPAND_IN_PROGRESS"  # #47

    r = client.post(f"/api/v1/kbs/{kb}/expand", json={"scope": "wrong"})
    assert r.status_code == 422  # scope Literal 校验 #1

    r = client.post("/api/v1/kbs/99999/expand", json={"scope": "kb"})
    assert r.status_code == 404 and r.json()["code"] == "KB_NOT_FOUND"


def test_router_expand_job_enqueued_payload(client: TestClient, mock_llm):
    mock_llm(_expand_payload())
    kb = client.post("/api/v1/kbs", json={"name": "队列库"}).json()["kb_id"]
    out = client.post(f"/api/v1/kbs/{kb}/expand", json={"scope": "kb", "focus": "基础"}).json()
    row = client.portal.call(
        db.admin_q, "SELECT payload, type FROM job_task WHERE id = ?", (out["job_id"],)
    )[0]
    assert row["type"] == "expand_doc"
    assert row["payload"] == json.dumps({"kb_id": kb}, ensure_ascii=False)
