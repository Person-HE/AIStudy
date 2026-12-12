"""T-029 定域异常分支单测·goals 面（02-ding-domain.md T-029 规则 4/6）。

覆盖码（规则 6，本文件负责）：#1 #8 #9 #45 #29。
AC-004-2（规则 4）：POST /goals/{id}/refine→202 job→重拆完成 LP 树更新（T-024 联调口径）。
TestClient 真启 app（lifespan 含 worker）；AI 走注入 transport，不落真网络。
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.ai_core.llm import reset_circuit, set_transport
from app.ai_core.schemas import TransportResult
from app.core import db
from app.jobs.types import JobType
from tests.conftest import UNREACHABLE

NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
FAR_FUTURE = "2999-01-01T00:00:00Z"

DECOMPOSE_V1 = json.dumps(
    {
        "kp_list": [
            {
                "kp_title": "持琴与拨弦",
                "lp_list": [
                    {"lp_title": "认识琴弦", "est_minutes": 4},
                    {"lp_title": "空弦练习", "est_minutes": 6},
                ],
            }
        ]
    },
    ensure_ascii=False,
)
DECOMPOSE_V2 = json.dumps(
    {
        "kp_list": [
            {
                "kp_title": "持琴与拨弦",
                "lp_list": [
                    {"lp_title": "认识琴弦", "est_minutes": 3},
                    {"lp_title": "空弦练习", "est_minutes": 4},
                ],
            },
            {
                "kp_title": "C 大调音阶",
                "lp_list": [
                    {"lp_title": "爬格子", "est_minutes": 8},
                    {"lp_title": "节拍器跟练", "est_minutes": 10},
                    {"lp_title": "换把初探", "est_minutes": 5},
                ],
            },
        ]
    },
    ensure_ascii=False,
)


class ScriptTransport:
    """按序回放，耗尽后重复最后一条。"""

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.n = 0

    async def complete(self, messages, *, timeout, json_mode=False, max_tokens: int | None = None) -> TransportResult:
        text = self.replies[min(self.n, len(self.replies) - 1)]
        self.n += 1
        return TransportResult(text=text, tokens_in=1, tokens_out=1)

    async def stream(self, messages, *, first_byte_timeout):  # pragma: no cover
        raise AssertionError("decompose 走非流式结构化调用")
        yield ""


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t029_goals.db")
    reset_circuit()
    with TestClient(main_mod.app) as c:
        yield c
    set_transport(UNREACHABLE)
    reset_circuit()


def _create(client: TestClient, description: str = "学吉他", **kw) -> dict:
    r = client.post(
        "/api/v1/goals",
        json={
            "description": description,
            "source_text": kw.get("source_text", ""),
            "diagnostic_id": kw.get("diagnostic_id"),
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _seed_manual_goal(description: str, *, kb_id: Optional[int] = None) -> int:
    row = await db.q_one(
        "INSERT INTO goal (user_id, description, source_text, kb_id, status, created_at) "
        "VALUES (:user_id, :d, '', :kb, 'active', :now) RETURNING id",
        {"d": description, "kb": kb_id, "now": NOW},
    )
    return row["id"]


async def _seed_pending_job(goal_id: int) -> int:
    """远期 next_run_at 的 pending job：worker 不领取，decompose 推导确定性。"""
    row = await db.q_one(
        "INSERT INTO job_task (user_id, type, payload, status, runs, next_run_at, created_at) "
        "VALUES (:user_id, :t, :p, 'pending', 0, :nt, :now) RETURNING id",
        {
            "t": JobType.DECOMPOSE.value,
            "p": json.dumps({"goal_id": goal_id}),
            "nt": FAR_FUTURE,
            "now": NOW,
        },
    )
    return row["id"]


def _count(client: TestClient, table: str) -> int:
    where = "user_id = 1"
    params: tuple = ()
    if table == "job_task":
        # T-072 起调度类任务（review_dispatch/notice_dispatch/backup/purge）由
        # lifespan 自续常驻基线——计数账只对业务加塞负责，剔除调度基线行。
        from app.jobs.types import SCHEDULED_TYPES

        names = tuple(sorted(t.value for t in SCHEDULED_TYPES))
        where += f" AND type NOT IN ({','.join('?' * len(names))})"
        params = names
    rows = client.portal.call(db.admin_q, f"SELECT COUNT(*) AS n FROM {table} WHERE {where}", params)
    return rows[0]["n"]


# --------------------------------------------------------------------------- #
# 规则 6 码面：#1 表单校验（描述空/超长/非法枚举）
# --------------------------------------------------------------------------- #
def test_create_validation_error_code1(client: TestClient):
    r = client.post("/api/v1/goals", json={"description": "", "source_text": "", "diagnostic_id": None})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"  # #1
    r = client.post("/api/v1/goals", json={"description": "长" * 501, "source_text": "", "diagnostic_id": None})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert _count(client, "goal") == 0  # 校验失败不落库


# --------------------------------------------------------------------------- #
# 规则 6 码面：#8 diagnostic_id 指向不存在结果
# --------------------------------------------------------------------------- #
def test_create_unknown_diagnostic_code8(client: TestClient):
    r = client.post("/api/v1/goals", json={"description": "关联幽灵诊断", "source_text": "", "diagnostic_id": 999})
    assert r.status_code == 404 and r.json()["code"] == "DIAGNOSTIC_NOT_FOUND"  # #8
    assert _count(client, "goal") == 0


# --------------------------------------------------------------------------- #
# 规则 6 码面：#9 详情/refine 目标不存在
# --------------------------------------------------------------------------- #
def test_missing_goal_code9_detail_and_refine(client: TestClient):
    r = client.get("/api/v1/goals/99999")
    assert r.status_code == 404 and r.json()["code"] == "GOAL_NOT_FOUND"  # #9
    r = client.post("/api/v1/goals/99999/refine", json={"target_depth": "learning_point"})
    assert r.status_code == 404 and r.json()["code"] == "GOAL_NOT_FOUND"


# --------------------------------------------------------------------------- #
# 规则 6 码面：#45 active 配额 50
# --------------------------------------------------------------------------- #
def test_goal_limit_code45_at_quota(client: TestClient):
    async def seed(n: int):
        for i in range(n):
            await db.execute(
                "INSERT INTO goal (user_id, description, source_text, status, created_at) "
                "VALUES (:user_id, :d, '', 'active', :now)",
                {"d": f"预置{i}", "now": NOW},
            )

    client.portal.call(seed, 50)  # 已满配额（GOAL_ACTIVE_QUOTA=50）
    r = client.post("/api/v1/goals", json={"description": "第51个", "source_text": "", "diagnostic_id": None})
    assert r.status_code == 400 and r.json()["code"] == "GOAL_LIMIT"  # #45
    assert r.json()["message"] == "目标数量已达上限，先完成或归档一些目标"
    assert _count(client, "goal") == 50  # 拒绝即 0 落库（含 job/kb 无新增）
    assert _count(client, "job_task") == 0


# --------------------------------------------------------------------------- #
# 规则 6 码面：#29 refine 锁定（KB 下任何 LP 非未学；REFINE_LOCKED 复用码，B13#3）
# --------------------------------------------------------------------------- #
def test_refine_locked_code29(client: TestClient):
    async def build() -> tuple[int, int]:
        kb = await db.q_one(
            "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, 'kb-lock', :now) RETURNING id",
            {"now": NOW},
        )
        gid = await _seed_manual_goal("在学的目标", kb_id=kb["id"])
        await _seed_pending_job(gid)
        kp = await db.q_one(
            "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
            "VALUES (:user_id, :kb, 'k', '', 1, :now) RETURNING id",
            {"kb": kb["id"], "now": NOW},
        )
        lp = await db.q_one(
            "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
            "VALUES (:user_id, :kp, 'l', 5, '学习中', 1, :now) RETURNING id",
            {"kp": kp["id"], "now": NOW},
        )
        return gid, lp["id"]

    gid, lp_id = client.portal.call(build)
    r = client.post(f"/api/v1/goals/{gid}/refine", json={"target_depth": "learning_point"})
    assert r.status_code == 409 and r.json()["code"] == "INVALID_STATE_TRANSITION"  # #29
    assert r.json()["details"]["learning_point_id"] == lp_id
    # 锁定拒绝不排队：pending job 仍是种子那条
    assert _count(client, "job_task") == 1


# --------------------------------------------------------------------------- #
# 规则 4（AC-004-2）：refine→202 job→重拆完成 LP 树更新
# --------------------------------------------------------------------------- #
def test_ac004_2_refine_202_rebuild_updates_lp_tree(client: TestClient):
    # 首拆吐 V1、重拆吐 V2（同一 transport 按序回放，避免与 worker tick 的时序竞态）
    set_transport(ScriptTransport([DECOMPOSE_V1, DECOMPOSE_V2]))
    reset_circuit()
    got = _create(client, "重拆的")

    def wait_ready(timeout_s: float = 20.0) -> str:
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            st = client.get(f"/api/v1/goals/{got['goal_id']}").json()["decompose"]["status"]
            if st in ("ready", "failed"):
                return st
            time.sleep(0.3)
        return "timeout"

    assert wait_ready() == "ready"
    assert _count(client, "learning_point") == 2

    r = client.post(f"/api/v1/goals/{got['goal_id']}/refine", json={"target_depth": "learning_point"})
    assert r.status_code == 202 and set(r.json()) == {"job_id"}  # 契约 §3 体形
    assert r.json()["job_id"] != got["job_id"]  # 原 job 已 done → 新开重拆任务

    set_transport(ScriptTransport([DECOMPOSE_V2]))  # 重拆给更细的树（2 KP / 5 LP）
    assert wait_ready() == "ready"
    detail = client.get(f"/api/v1/goals/{got['goal_id']}").json()
    assert len(detail["path"]["kp_order"]) == 2  # 最新 path=重拆新树
    assert _count(client, "learning_path") == 2  # 旧树保留、新树追加
    assert _count(client, "learning_point") == 2 + 5  # LP 树更新
