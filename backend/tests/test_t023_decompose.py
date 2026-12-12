"""T-023 decompose 拆解任务测试（决策点③；flows §3，#10/#11/#46）。

七用例（02-ding-domain.md T-023 验收口径）：
1 合法拆解全表落库；2 0 KP→#11 且退避 4 次后 failed、不落半截；
3 est>10 重试仍超→#10（每次尝试 2 次 AI 调用）；4 防重复用 job_id；
5 est 缺失/<3→默认 3；6 事务中途抛错整体回滚；7 goal 不存在→last_error 存码名。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import pytest

from app.ai_core import llm
from app.ai_core.llm import set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.core.errors import AppError
from app.jobs import queue, worker
from app.jobs.tasks import decompose
from app.jobs.types import JobType
from tests.conftest import UNREACHABLE

NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

OK_TEXT = json.dumps(
    {
        "kp_list": [
            {
                "kp_title": "数据库基础",
                "lp_list": [
                    {"lp_title": "理解表与行", "est_minutes": 5},
                    {"lp_title": "手跑 SELECT", "est_minutes": 8},
                ],
            }
        ]
    },
    ensure_ascii=False,
)
EMPTY_KP = '{"kp_list": []}'
OVER_TEXT = json.dumps(
    {
        "kp_list": [
            {"kp_title": "索引", "lp_list": [{"lp_title": "一大块", "est_minutes": 15}]}
        ]
    },
    ensure_ascii=False,
)
OVER_TEXT_RETRY = json.dumps(
    {
        "kp_list": [
            {"kp_title": "索引", "lp_list": [{"lp_title": "还是大", "est_minutes": 20}]}
        ]
    },
    ensure_ascii=False,
)
EST_EDGE_TEXT = json.dumps(
    {
        "kp_list": [
            {
                "kp_title": "事务",
                "lp_list": [
                    {"lp_title": "缺省 est"},
                    {"lp_title": "低于下界", "est_minutes": 1},
                    {"lp_title": "正常", "est_minutes": 7},
                ],
            }
        ]
    },
    ensure_ascii=False,
)


class FakeTransport:
    """按序回放 replies；耗尽后重复最后一条。记录每次调用 messages。"""

    def __init__(self, replies: list[str]) -> None:
        self.replies = replies
        self.calls: list[list[dict[str, str]]] = []

    async def complete(
        self, messages: list[dict[str, str]], *, timeout: float, json_mode: bool = False, max_tokens: int | None = None
    ) -> TransportResult:
        self.calls.append(list(messages))
        text = self.replies[min(len(self.calls) - 1, len(self.replies) - 1)]
        return TransportResult(text=text, tokens_in=1, tokens_out=1)

    async def stream(self, messages, *, first_byte_timeout):  # pragma: no cover
        raise AssertionError("decompose 必须走非流式结构化调用")
        yield ""


@pytest.fixture()
async def fake():
    llm.reset_circuit()
    transport = FakeTransport([OK_TEXT])
    set_transport(transport)
    yield transport
    set_transport(UNREACHABLE)
    llm.reset_circuit()


async def seed_goal(description: str = "学会 SQLite", with_kb: bool = True) -> int:
    kb_id: Optional[int] = None
    if with_kb:
        await db.execute(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, :n, :now)",
            {"n": f"目标：{description[:30]}", "now": NOW},
        )
        kb_id = await db.scalar(
            "SELECT id FROM knowledge_base WHERE user_id = :user_id ORDER BY id DESC LIMIT 1", {}
        )
    row = await db.q_one(
        "INSERT INTO goal (user_id, description, source_text, diagnostic_id, kb_id, created_at) "
        "VALUES (:user_id, :d, '', NULL, :kb, :now) RETURNING id",
        {"d": description, "kb": kb_id, "now": NOW},
    )
    return row["id"]


async def run_job_once(job_id: int) -> None:
    """把 next_run_at 提前后 claim 并执行一次（模拟退避到期）。"""
    await db.admin_execute(
        "UPDATE job_task SET next_run_at = ? WHERE id = ? AND user_id = 1", ("2000-01-01T00:00:00Z", job_id)
    )
    claimed = await queue.claim(1)
    assert len(claimed) == 1
    await worker._run_one(claimed[0])


async def job_row(job_id: int) -> dict[str, Any]:
    return await db.admin_q("SELECT status, runs, last_error, payload FROM job_task WHERE id = ?", (job_id,))


# --------------------------------------------------------------------------- #
# 用例 1：合法拆解 → learning_path/plan/checklist_item/knowledge_point/
#         learning_point/checklist_item_lp 全表落库
# --------------------------------------------------------------------------- #
async def test_full_decompose_persists_all_tables(db_conn, fake):
    fake.replies = [OK_TEXT]
    goal_id = await seed_goal()

    job_id = await decompose.enqueue_decompose(goal_id)
    await run_job_once(job_id)

    row = await job_row(job_id)
    assert row[0]["status"] == "done"
    result = json.loads(row[0]["payload"])["result"]

    paths = await db.q("SELECT * FROM learning_path WHERE user_id = :user_id", {})
    assert len(paths) == 1 and paths[0]["goal_id"] == goal_id
    kp_rows = await db.q("SELECT * FROM knowledge_point WHERE user_id = :user_id ORDER BY id", {})
    assert len(kp_rows) == 1
    assert json.loads(paths[0]["kp_order"]) == [kp_rows[0]["id"]]
    goal_kb = await db.scalar("SELECT kb_id FROM goal WHERE id = :g AND user_id = :user_id", {"g": goal_id})
    assert kp_rows[0]["kb_id"] == goal_kb  # KP 挂目标专属知识库
    assert kp_rows[0]["summary"] == ""  # schema 无 summary → 空串（登记偏差）

    plans = await db.q("SELECT * FROM plan WHERE user_id = :user_id", {})
    assert len(plans) == 1
    monday = date_from_iso(plans[0]["week_start"])
    assert monday.weekday() == 0  # CHECK：week_start 必为周一
    assert plans[0]["path_id"] == paths[0]["id"]

    items = await db.q("SELECT * FROM checklist_item WHERE user_id = :user_id ORDER BY date", {})
    assert len(items) == 7  # 周一..周日
    assert [it["date"] for it in items] == [
        (monday + timedelta(days=i)).isoformat() for i in range(7)
    ]

    lps = await db.q("SELECT * FROM learning_point WHERE user_id = :user_id ORDER BY id", {})
    assert [l["est_minutes"] for l in lps] == [5, 8]
    assert all(l["status"] == "未学" for l in lps)
    assert all(l["kp_id"] == kp_rows[0]["id"] for l in lps)

    links = await db.q(
        "SELECT checklist_item_id, learning_point_id, order_index FROM checklist_item_lp "
        "WHERE user_id = :user_id ORDER BY learning_point_id",
        {},
    )
    assert len(links) == 2
    # 平铺：LP 全序按日轮转（idx%7）→ 第 1 个周一、第 2 个周二
    assert links[0]["checklist_item_id"] == items[0]["id"]
    assert links[1]["checklist_item_id"] == items[1]["id"]
    assert result["path_id"] == paths[0]["id"] and result["plan_id"] == plans[0]["id"]


def date_from_iso(s: str):
    from datetime import date

    return date.fromisoformat(s)


# --------------------------------------------------------------------------- #
# 用例 2：0 KP → #11；退避 4 次后 failed；learning_path/plan 0 行；goal 保留
# --------------------------------------------------------------------------- #
async def test_zero_kp_backs_off_then_failed_without_partial_rows(db_conn, fake):
    fake.replies = [EMPTY_KP]
    goal_id = await seed_goal()
    job_id = await decompose.enqueue_decompose(goal_id)

    for i in range(4):
        await run_job_once(job_id)
        row = await job_row(job_id)
        if i < 3:
            assert row[0]["status"] == "pending"  # 退避中
        else:
            assert row[0]["status"] == "failed"
            assert row[0]["last_error"] == "DECOMPOSE_FAILED"

    for table in ("learning_path", "plan", "checklist_item", "knowledge_point", "learning_point"):
        got = await db.q(f"SELECT id FROM {table} WHERE user_id = :user_id", {})
        assert not got, table
    goal = await db.q_one("SELECT id FROM goal WHERE id = :g AND user_id = :user_id", {"g": goal_id})
    assert goal is not None  # 失败不删 goal，可重试（#11 文案口径）


# --------------------------------------------------------------------------- #
# 用例 3：est>10 → 浓缩重试 1 次仍超 → #10；每次尝试共 2 次 AI 调用
# --------------------------------------------------------------------------- #
async def test_over_budget_condense_retry_then_not_atomic(db_conn, fake):
    fake.replies = [OVER_TEXT, OVER_TEXT_RETRY]
    goal_id = await seed_goal()

    with pytest.raises(AppError) as ei:
        await decompose.handle(1, {"goal_id": goal_id})
    assert ei.value.code.name == "DECOMPOSE_NOT_ATOMIC"
    assert len(fake.calls) == 2  # 首拆 + 浓缩重拆各一次
    # 重拆调用带浓缩指令与 previous
    assert "超过 10 分钟" in fake.calls[1][1]["content"]
    assert "previous" in fake.calls[1][1]["content"]

    for table in ("learning_path", "plan", "learning_point"):
        got = await db.q(f"SELECT id FROM {table} WHERE user_id = :user_id", {})
        assert not got, table


# --------------------------------------------------------------------------- #
# 用例 4：防重——同 goal 存在 pending/running job → 复用原 job_id
# --------------------------------------------------------------------------- #
async def test_enqueue_reuses_pending_or_running_job(db_conn, fake):
    goal_id = await seed_goal()
    job1 = await decompose.enqueue_decompose(goal_id)
    job2 = await decompose.enqueue_decompose(goal_id)
    assert job1 == job2  # pending 复用

    claimed = await queue.claim(1)
    assert claimed[0]["id"] == job1  # → running
    job3 = await decompose.enqueue_decompose(goal_id)
    assert job3 == job1  # running 复用

    other_goal = await seed_goal("另一个目标")
    job4 = await decompose.enqueue_decompose(other_goal)
    assert job4 != job1  # 不同 goal 新开任务


# --------------------------------------------------------------------------- #
# 用例 5：AI 忽略 est_minutes（缺失/<3）→ 默认节奏取 3；正常值保留
# --------------------------------------------------------------------------- #
async def test_est_missing_or_below_min_defaults_to_3(db_conn, fake):
    fake.replies = [EST_EDGE_TEXT]
    goal_id = await seed_goal()
    job_id = await decompose.enqueue_decompose(goal_id)
    await run_job_once(job_id)
    assert (await job_row(job_id))[0]["status"] == "done"

    lps = await db.q("SELECT est_minutes FROM learning_point WHERE user_id = :user_id ORDER BY id", {})
    assert [l["est_minutes"] for l in lps] == [3, 3, 7]


# --------------------------------------------------------------------------- #
# 用例 6：事务中途抛错 → 整体回滚，任何业务表 0 行
# --------------------------------------------------------------------------- #
async def test_mid_transaction_error_rolls_back_everything(db_conn, fake, monkeypatch):
    goal_id = await seed_goal()
    real_execute = db.execute

    async def boom(sql: str, params: dict[str, Any] | None = None):
        if "INSERT INTO checklist_item_lp" in sql:
            raise RuntimeError("模拟落库中途失败")
        return await real_execute(sql, params)

    monkeypatch.setattr(db, "execute", boom)
    with pytest.raises(RuntimeError):
        await decompose.handle(1, {"goal_id": goal_id})
    monkeypatch.setattr(db, "execute", real_execute)

    for table in ("learning_path", "plan", "checklist_item", "knowledge_point", "learning_point"):
        got = await db.q(f"SELECT id FROM {table} WHERE user_id = :user_id", {})
        assert not got, table


# --------------------------------------------------------------------------- #
# 用例 7：goal 不存在 → GOAL_NOT_FOUND 码名落 last_error（供 T-024 推导消费）
# --------------------------------------------------------------------------- #
async def test_missing_goal_stores_code_name_in_last_error(db_conn, fake):
    job_id = await queue.enqueue(JobType.DECOMPOSE.value, {"goal_id": 99999})
    await run_job_once(job_id)
    row = await job_row(job_id)
    assert row[0]["status"] == "pending"  # 首次失败退避中
    assert row[0]["last_error"] == "GOAL_NOT_FOUND"
