"""T-024 goals API 测试（02-ding-domain.md T-024 验收四条+规则分支）。

TestClient 真启 app（lifespan 含 worker）；decompose 推导用例用 admin 预置 job 行
（pending 置 next_run_at 远期，worker 不领取，断言确定性）。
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

DECOMPOSE_OK = json.dumps(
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


class RepeatTransport:
    """按序回放，耗尽后重复最后一条（worker 异步领取时调用次数不可精确预知）。"""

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
    db_path = tmp_path / "t024.db"
    monkeypatch.setattr(main_mod, "DB_PATH", db_path)
    with TestClient(main_mod.app) as c:
        yield c
    set_transport(UNREACHABLE)
    reset_circuit()


def _create(client: TestClient, description: str = "学吉他", **kw) -> dict:
    body = {"description": description, "source_text": kw.get("source_text", ""),
            "diagnostic_id": kw.get("diagnostic_id")}
    r = client.post("/api/v1/goals", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _seed_job(goal_id: int, status: str, *, last_error: Optional[str] = None,
                    next_run: str = FAR_FUTURE) -> int:
    row = await db.q_one(
        "INSERT INTO job_task (user_id, type, payload, status, runs, next_run_at, last_error, created_at) "
        "VALUES (:user_id, :t, :p, :st, 0, :nt, :err, :now) RETURNING id",
        {
            "t": JobType.DECOMPOSE.value,
            "p": json.dumps({"goal_id": goal_id}),
            "st": status,
            "nt": next_run,
            "err": last_error,
            "now": NOW,
        },
    )
    return row["id"]


async def _count(table: str) -> int:
    return await db.scalar(f"SELECT COUNT(*) FROM {table} WHERE user_id = :user_id", {})  # noqa: S608


# --------------------------------------------------------------------------- #
# 规则 1：POST /goals 契约体形 + 专属 KB（#goal_id 裁定）+ 201 三字段
# --------------------------------------------------------------------------- #
def test_create_goal_201_contract_shape_and_kb(client: TestClient):
    got = _create(client, "学吉他")
    assert set(got) == {"goal_id", "job_id", "kb_id"}

    rows = client.portal.call(db.admin_q, "SELECT g.id, g.description, g.status, g.kb_id, k.name "
                                          "FROM goal g JOIN knowledge_base k ON k.id = g.kb_id "
                                          "WHERE g.id = ?", (got["goal_id"],))
    assert rows[0]["status"] == "active"
    assert rows[0]["name"] == f"目标：学吉他#{got['goal_id']}"  # 用户裁定 2026-10-19：追加 #goal_id
    jobs = client.portal.call(db.admin_q,
                              "SELECT status, payload FROM job_task WHERE id = ?", (got["job_id"],))
    assert json.loads(jobs[0]["payload"])["goal_id"] == got["goal_id"]


def test_create_goal_validation_and_refs(client: TestClient):
    r = client.post("/api/v1/goals", json={"description": "", "source_text": "", "diagnostic_id": None})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"  # #1
    r = client.post("/api/v1/goals", json={"description": "长" * 501, "source_text": "", "diagnostic_id": None})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    r = client.post("/api/v1/goals", json={"description": "ok", "source_text": "", "diagnostic_id": 999})
    assert r.status_code == 404 and r.json()["code"] == "DIAGNOSTIC_NOT_FOUND"  # #8
    got = _create(client, "零诊断", diagnostic_id=0)  # 0 按缺省（用户裁定）
    assert got["goal_id"]


def test_same_description_twice_allowed_distinct_kbs(client: TestClient):
    a = _create(client, "学吉他")
    b = _create(client, "学吉他")  # 验收条：同名 goal 允许
    assert a["goal_id"] != b["goal_id"] and a["kb_id"] != b["kb_id"]
    names = client.portal.call(db.admin_q,
                               "SELECT name FROM knowledge_base WHERE id IN (?, ?) ORDER BY id",
                               (a["kb_id"], b["kb_id"]))
    assert [n["name"] for n in names] == [f"目标：学吉他#{a['goal_id']}", f"目标：学吉他#{b['goal_id']}"]


def test_quota_51st_active_goal_rejected(client: TestClient):
    async def seed(n: int):
        for i in range(n):
            await db.execute(
                "INSERT INTO goal (user_id, description, source_text, status, created_at) "
                "VALUES (:user_id, :d, '', 'active', :now)",
                {"d": f"预置{i}", "now": NOW},
            )

    client.portal.call(seed, 49)
    got = _create(client, "第50个")  # 49+1=50 仍在配额内
    assert got["goal_id"]
    r = client.post("/api/v1/goals", json={"description": "第51个", "source_text": "", "diagnostic_id": None})
    assert r.status_code == 400 and r.json()["code"] == "GOAL_LIMIT"  # #45
    assert client.portal.call(_count, "goal") == 50  # 未落库


# --------------------------------------------------------------------------- #
# 规则 2：GET /goals 状态过滤 + decompose 推导（T-023 规则 3）
# --------------------------------------------------------------------------- #
def test_list_status_filter_and_derivation(client: TestClient):
    created = _create(client, "待拆的")

    async def seed():
        # 手工 goal（不触发 worker 领取）+ 各状态 decompose job
        ids = {}
        for name, st, err in [
            ("g_run", "running", None),
            ("g_ready", "done", None),
            ("g_failed", "failed", "DECOMPOSE_NOT_ATOMIC"),
            ("g_arch", "done", None),
        ]:
            row = await db.q_one(
                "INSERT INTO goal (user_id, description, source_text, status, created_at) "
                "VALUES (:user_id, :d, '', :st, :now) RETURNING id",
                {"d": name, "st": "archived" if name == "g_arch" else "active", "now": NOW},
            )
            ids[name] = row["id"]
            await _seed_job(row["id"], st, last_error=err)
        return ids

    ids = client.portal.call(seed)

    items = client.get("/api/v1/goals").json()["items"]
    by_id = {it["goal_id"]: it for it in items}
    assert ids["g_arch"] not in by_id  # 默认 active 过滤
    assert set(by_id) == {created["goal_id"], ids["g_run"], ids["g_ready"], ids["g_failed"]}
    assert by_id[ids["g_run"]]["decompose"] == {"status": "running"}
    assert by_id[ids["g_ready"]]["decompose"]["status"] == "ready"
    assert by_id[ids["g_failed"]]["decompose"] == {
        "status": "failed",
        "error_code": "DECOMPOSE_NOT_ATOMIC",
    }
    # 契约列表五字段；手工种子 goal 无 kb_id（NULL）按 exclude_none 省略（kb_id:int? 契约可空口径）
    assert set(by_id[created["goal_id"]]) == {"goal_id", "description", "status", "kb_id", "decompose"}
    assert all(
        set(it) <= {"goal_id", "description", "status", "kb_id", "decompose"}
        and {"goal_id", "description", "status", "decompose"} <= set(it)
        for it in items
    )

    all_items = client.get("/api/v1/goals", params={"status": "all"}).json()["items"]
    assert ids["g_arch"] in {it["goal_id"] for it in all_items}
    arch = client.get("/api/v1/goals", params={"status": "archived"}).json()["items"]
    assert {it["goal_id"] for it in arch} == {ids["g_arch"]}
    bad = client.get("/api/v1/goals", params={"status": "bogus"})
    assert bad.status_code == 422 and bad.json()["code"] == "VALIDATION_ERROR"


# --------------------------------------------------------------------------- #
# 规则 3：GET /goals/{id} 详情（404 #9；ready 附 path/plans）
# --------------------------------------------------------------------------- #
def test_detail_404_and_ready_payload(client: TestClient):
    r = client.get("/api/v1/goals/999")
    assert r.status_code == 404 and r.json()["code"] == "GOAL_NOT_FOUND"  # #9

    async def build():
        row = await db.q_one(
            "INSERT INTO goal (user_id, description, source_text, created_at) "
            "VALUES (:user_id, '详单', '', :now) RETURNING id",
            {"now": NOW},
        )
        gid = row["id"]
        jid = await _seed_job(gid, "pending")
        return gid, jid

    gid, jid = client.portal.call(build)
    detail = client.get(f"/api/v1/goals/{gid}").json()
    assert detail["decompose"] == {"status": "pending"}
    assert "path" not in detail and "plans" not in detail

    async def finish():
        await db.admin_execute("UPDATE job_task SET status='done' WHERE id = ?", (jid,))
        monday = await _monday()
        lp = await db.q_one(
            "INSERT INTO learning_path (user_id, goal_id, kp_order, created_at) "
            "VALUES (:user_id, :g, '[7,8]', :now) RETURNING id",
            {"g": gid, "now": NOW},
        )
        pl = await db.q_one(
            "INSERT INTO plan (user_id, path_id, week_start, created_at) "
            "VALUES (:user_id, :p, :w, :now) RETURNING id",
            {"p": lp["id"], "w": monday, "now": NOW},
        )
        return lp["id"], pl["id"]

    async def _monday() -> str:
        from datetime import timedelta

        d = datetime.now(timezone.utc).date()
        return (d - timedelta(days=d.weekday())).isoformat()

    path_id, plan_id = client.portal.call(finish)
    detail = client.get(f"/api/v1/goals/{gid}").json()
    assert detail["decompose"]["status"] == "ready"
    assert detail["path"] == {"path_id": path_id, "kp_order": [7, 8]}
    assert detail["plans"] == [{"plan_id": plan_id, "week_start": detail["plans"][0]["week_start"]}]
    assert datetime.strptime(detail["plans"][0]["week_start"], "%Y-%m-%d").weekday() == 0


# --------------------------------------------------------------------------- #
# 规则 4：refine 守卫 + 202；（验收 4）重拆完成后 LP 树更新
# --------------------------------------------------------------------------- #
def test_refine_guard_409_when_any_lp_started(client: TestClient):
    got = _create(client, "在学的目标")

    async def seed_started_lp():
        kb = await db.scalar("SELECT kb_id FROM goal WHERE id = :g AND user_id = :user_id", {"g": got["goal_id"]})
        kp = await db.q_one(
            "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
            "VALUES (:user_id, :kb, 'k', '', 1, :now) RETURNING id",
            {"kb": kb, "now": NOW},
        )
        await db.execute(
            "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
            "VALUES (:user_id, :kp, 'l', 5, '学习中', 1, :now)",
            {"kp": kp["id"], "now": NOW},
        )

    client.portal.call(seed_started_lp)
    r = client.post(f"/api/v1/goals/{got['goal_id']}/refine", json={"target_depth": "learning_point"})
    assert r.status_code == 409 and r.json()["code"] == "INVALID_STATE_TRANSITION"  # #29（REFINE_LOCKED 复用）
    r = client.post(f"/api/v1/goals/{got['goal_id']}/refine", json={"target_depth": "kp"})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"  # 枚举仅 learning_point
    r = client.post("/api/v1/goals/999/refine", json={"target_depth": "learning_point"})
    assert r.status_code == 404 and r.json()["code"] == "GOAL_NOT_FOUND"


def test_refine_202_and_rebuild_updates_lp_tree(client: TestClient):
    set_transport(RepeatTransport([DECOMPOSE_OK]))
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
    first_paths = client.portal.call(_count, "learning_path")
    first_lps = client.portal.call(_count, "learning_point")
    assert first_paths == 1 and first_lps == 2

    r = client.post(f"/api/v1/goals/{got['goal_id']}/refine", json={"target_depth": "learning_point"})
    assert r.status_code == 202 and set(r.json()) == {"job_id"}
    assert r.json()["job_id"] != got["job_id"]  # 原 job 已 done → 新开任务
    assert wait_ready() == "ready"
    assert client.portal.call(_count, "learning_path") == first_paths + 1  # 全树重拆新 path
    assert client.portal.call(_count, "learning_point") == first_lps + 2  # LP 树更新
    detail = client.get(f"/api/v1/goals/{got['goal_id']}").json()
    assert len(detail["path"]["kp_order"]) == 1


# --------------------------------------------------------------------------- #
# 规则 5：契约无 DELETE /goals 端点
# --------------------------------------------------------------------------- #
def test_no_delete_endpoint(client: TestClient):
    got = _create(client, "删不掉的")
    r = client.delete(f"/api/v1/goals/{got['goal_id']}")
    assert r.status_code == 405  # SPAStaticFiles/路由 405，未实现删除（B19 同类口径）
