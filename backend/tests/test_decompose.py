"""T-029 定域异常分支单测·decompose 面（02-ding-domain.md T-029 规则 3/5/6）。

- AC-004-1（规则 3）：mock AI→KP/LP 树全落库、est_minutes∈[3,10]、checklist_item_lp 关联齐全。
- 规则 5（实现性验收，无 AC 编号不误挂）：拆解超时→job 退避 3 次→failed 状态可见（经 GET
  /goals/{id} 的 decompose 推导消费）；0 KP/0 LP→job failed 且事务回滚 0 行残留。
- 覆盖码（规则 6，本文件负责）：#10 #11。TestClient 外的异步口径=db_conn+注入 transport。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import pytest

from app.ai_core import llm
from app.ai_core.llm import set_transport
from app.ai_core.schemas import LLMTimeout, TransportResult
from app.core import db
from app.core.errors import AppError
from app.jobs import queue, worker
from app.jobs.tasks import decompose
from app.modules.goals import service as goals_service
from tests.conftest import UNREACHABLE

NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

TREE_TEXT = json.dumps(
    {
        "kp_list": [
            {
                "kp_title": "数据库基础",
                "lp_list": [
                    {"lp_title": "理解表与行", "est_minutes": 5},
                    {"lp_title": "手跑 SELECT", "est_minutes": 3},
                ],
            },
            {
                "kp_title": "索引与事务",
                "lp_list": [
                    {"lp_title": "B+树直觉", "est_minutes": 10},
                    {"lp_title": "低于下界", "est_minutes": 1},
                    {"lp_title": "缺省 est"},
                ],
            },
        ]
    },
    ensure_ascii=False,
)
EMPTY_KP = '{"kp_list": []}'
EMPTY_LP = json.dumps(
    {"kp_list": [{"kp_title": "光杆 KP", "lp_list": []}]}, ensure_ascii=False
)
OVER_TEXT = json.dumps(
    {"kp_list": [{"kp_title": "索引", "lp_list": [{"lp_title": "一大块", "est_minutes": 15}]}]},
    ensure_ascii=False,
)
OVER_RETRY = json.dumps(
    {"kp_list": [{"kp_title": "索引", "lp_list": [{"lp_title": "还是大", "est_minutes": 20}]}]},
    ensure_ascii=False,
)


class ScriptTransport:
    """按序回放 replies，耗尽后重复最后一条；记录调用 messages。"""

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.calls: list[list[dict[str, str]]] = []

    async def complete(self, messages, *, timeout, json_mode=False, max_tokens: int | None = None) -> TransportResult:
        self.calls.append(list(messages))
        text = self.replies[min(len(self.calls) - 1, len(self.replies) - 1)]
        return TransportResult(text=text, tokens_in=1, tokens_out=1)

    async def stream(self, messages, *, first_byte_timeout):  # pragma: no cover
        raise AssertionError("decompose 走非流式结构化调用")
        yield ""


class TimeoutTransport:
    """单轮超时（error §4：非流式 30s+1 次退避→AI_TIMEOUT#22，供退避曲线消费）。"""

    async def complete(self, messages, *, timeout, json_mode=False, max_tokens: int | None = None):
        raise LLMTimeout("模拟 30s 超时")

    async def stream(self, messages, *, first_byte_timeout):  # pragma: no cover
        raise AssertionError("不对流")
        yield ""


@pytest.fixture(autouse=True)
async def _circuit():
    llm.reset_circuit()
    yield
    set_transport(UNREACHABLE)
    llm.reset_circuit()


async def run_job_once(job_id: int) -> None:
    """把 next_run_at 提前后 claim 并执行一次（模拟退避到期，T-023 口径）。"""
    await db.admin_execute(
        "UPDATE job_task SET next_run_at = ? WHERE id = ? AND user_id = 1",
        ("2000-01-01T00:00:00Z", job_id),
    )
    claimed = await queue.claim(1)
    assert len(claimed) == 1
    await worker._run_one(claimed[0])


async def job_row(job_id: int) -> dict[str, Any]:
    rows = await db.admin_q(
        "SELECT status, runs, last_error FROM job_task WHERE id = ?", (job_id,)
    )
    return rows[0]


async def count_all(*tables: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for t in tables:
        out[t] = await db.scalar(f"SELECT COUNT(*) FROM {t} WHERE user_id = :user_id", {})
    return out


BUSINESS = ("learning_path", "plan", "checklist_item", "knowledge_point",
           "learning_point", "checklist_item_lp")


# --------------------------------------------------------------------------- #
# 规则 3（AC-004-1）：合法拆解→树全落库、est∈[3,10]、关联齐全
# --------------------------------------------------------------------------- #
async def test_ac004_1_full_tree_est_bounds_and_links(db_conn):
    set_transport(ScriptTransport([TREE_TEXT]))
    got = await goals_service.create_goal("学会 SQLite", "", None)
    await run_job_once(got["job_id"])

    assert (await job_row(got["job_id"]))["status"] == "done"

    kps = await db.q("SELECT * FROM knowledge_point WHERE user_id = :user_id ORDER BY id", {})
    lps = await db.q("SELECT * FROM learning_point WHERE user_id = :user_id ORDER BY id", {})
    assert len(kps) == 2 and len(lps) == 5
    assert [l["est_minutes"] for l in lps] == [5, 3, 10, 3, 3]  # 越下界/缺省→默认节奏 3
    assert all(3 <= l["est_minutes"] <= 10 for l in lps)  # AC-004-1 硬界
    assert all(l["status"] == "未学" for l in lps)

    links = await db.q(
        "SELECT checklist_item_id, learning_point_id, order_index FROM checklist_item_lp "
        "WHERE user_id = :user_id ORDER BY learning_point_id",
        {},
    )
    assert len(links) == 5  # 关联齐全：每 LP 恰一条
    assert sorted(l["learning_point_id"] for l in links) == sorted(l["id"] for l in lps)
    assert len({l["learning_point_id"] for l in links}) == 5

    items = await db.q("SELECT id FROM checklist_item WHERE user_id = :user_id ORDER BY date", {})
    assert len(items) == 7  # 周一..周日
    plans = await db.q("SELECT * FROM plan WHERE user_id = :user_id", {})
    paths = await db.q("SELECT * FROM learning_path WHERE user_id = :user_id", {})
    assert len(plans) == 1 and len(paths) == 1
    assert json.loads(paths[0]["kp_order"]) == [k["id"] for k in kps]


# --------------------------------------------------------------------------- #
# 规则 5a：拆解超时→退避 3 次（1/5/15min）→failed；经 decompose 推导可见
# --------------------------------------------------------------------------- #
async def test_timeout_backs_off_three_times_then_failed_visible(db_conn):
    set_transport(TimeoutTransport())
    got = await goals_service.create_goal("超时的目标", "", None)
    job_id = got["job_id"]

    for attempt in range(1, 5):
        # 传输失败会开熔断（60s）；逐次复位以隔离“本次尝试=超时”语义，验证退避曲线本身
        llm.reset_circuit()
        await run_job_once(job_id)
        row = await job_row(job_id)
        assert row["runs"] == attempt
        if attempt <= 3:
            assert row["status"] == "pending"  # 退避中（下次 next_run_at 按曲线推后）
            assert row["last_error"] == "AI_TIMEOUT"
        else:
            assert row["status"] == "failed"  # 退避 3 次后第 4 次领取仍失败→failed
            assert row["last_error"] == "AI_TIMEOUT"

    detail = await goals_service.get_goal(got["goal_id"])
    assert detail["decompose"] == {"status": "failed", "error_code": "AI_TIMEOUT"}  # 状态可见
    assert all(v == 0 for v in (await count_all(*BUSINESS)).values())  # 不落半截


# --------------------------------------------------------------------------- #
# 规则 5b/规则 6 #11：0 KP→退避后 failed=DECOMPOSE_FAILED；0 LP→当场抛且回滚 0 行
# --------------------------------------------------------------------------- #
async def test_zero_kp_job_failed_visible_no_partial_rows(db_conn):
    set_transport(ScriptTransport([EMPTY_KP]))
    got = await goals_service.create_goal("空拆的目标", "", None)
    job_id = got["job_id"]

    for attempt in range(1, 5):
        await run_job_once(job_id)
        row = await job_row(job_id)
        assert row["last_error"] == "DECOMPOSE_FAILED"  # #11 码名落库供 decompose 推导消费
        if attempt <= 3:
            assert row["status"] == "pending"  # 退避中
        else:
            assert row["status"] == "failed"

    detail = await goals_service.get_goal(got["goal_id"])
    assert detail["decompose"] == {"status": "failed", "error_code": "DECOMPOSE_FAILED"}
    assert all(v == 0 for v in (await count_all(*BUSINESS)).values())
    goal = await db.q_one("SELECT id FROM goal WHERE id = :g AND user_id = :user_id", {"g": got["goal_id"]})
    assert goal is not None  # 失败不删 goal，可重试（#11 文案口径）


async def test_zero_lp_raises_code11_and_rolls_back(db_conn):
    set_transport(ScriptTransport([EMPTY_LP]))
    got = await goals_service.create_goal("光杆目标", "", None)
    with pytest.raises(AppError) as ei:
        await decompose.handle(999, {"goal_id": got["goal_id"]})
    assert ei.value.code.name == "DECOMPOSE_FAILED"  # #11（每 KP 下 LP≥1，规则 2b）
    assert all(v == 0 for v in (await count_all(*BUSINESS)).values())  # 事务回滚 0 行残留


# --------------------------------------------------------------------------- #
# 规则 6 #10：est>10 浓缩重试 1 次仍超→DECOMPOSE_NOT_ATOMIC，不落半截
# --------------------------------------------------------------------------- #
async def test_over_budget_not_atomic_after_condense(db_conn):
    fake = ScriptTransport([OVER_TEXT, OVER_RETRY])
    set_transport(fake)
    got = await goals_service.create_goal("大块目标", "", None)
    with pytest.raises(AppError) as ei:
        await decompose.handle(999, {"goal_id": got["goal_id"]})
    assert ei.value.code.name == "DECOMPOSE_NOT_ATOMIC"  # #10
    assert ei.value.details.get("over_budget")
    assert len(fake.calls) == 2  # 首拆+浓缩重拆各一次 AI 调用
    assert "超过 10 分钟" in fake.calls[1][1]["content"]
    assert all(v == 0 for v in (await count_all(*BUSINESS)).values())
