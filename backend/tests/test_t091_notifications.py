"""T-091 站内通知 API 单测（09-notifications-domain.md）。

映射表（任务→用例落点）：
- R1 写入服务：status 默认 unread；biz_ref=JSON {type,id} 落列；channel 非法拒绝。
- R1c 同 biz_ref 去重：未读 24h 内重复 notify 不加行（返回既有 id）；
       超窗/已读/异 id → 加行。
- R2 GET /notifications：三过滤、倒序、七字段、unread_count 准确、非法 status 防线；
       契约面 200/404 #2/204 幂等。
- R3 无 read-all 路由（路由表断言，验收 4）。
- R4a on_review_due 钩子→一条站内通知（biz_ref={type:review,id:task_id}；重复 emit 去重）。
- R4b decompose done/failed → notify；worker 终态接线集成（假任务 4 连败→failed→通知行）；
       媒体三类型 done → notify（biz_ref={type:media,id:lp_id}，同小点 24h 未读折一条）；
       无关任务类型静默。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.routing import APIRoute, iter_route_contexts
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db, hooks
from app.core import notify as notify_mod
from app.jobs import queue, worker
from app.modules.notifications import service as notifications_service
from tests.conftest import NOW, make_lp

_ISO = "%Y-%m-%dT%H:%M:%SZ"


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t091.db")
    with TestClient(main_mod.app) as c:
        yield c


# --------------------------------------------------------------------------- #
# R1 写入服务
# --------------------------------------------------------------------------- #
async def test_notify_basic_status_and_biz_ref(db_conn):  # noqa: ARG001 — 夹具排库
    nid = await notify_mod.notify("inapp", "标题", "正文", {"type": "review", "id": 7})
    rows = await db.admin_q("SELECT * FROM notification ORDER BY id")
    assert len(rows) == 1
    r = rows[0]
    assert int(r["id"]) == nid
    assert r["channel"] == "inapp"
    assert r["status"] == "unread"
    assert r["read_at"] is None
    # biz_ref 序列化=紧凑 JSON {type,id}（规则 1b 形态），可反解析回对象
    assert json.loads(r["biz_ref"]) == {"type": "review", "id": 7}
    assert r["title"] == "标题" and r["body"] == "正文"


async def test_notify_channel_rejected_and_no_ref(db_conn):  # noqa: ARG001
    with pytest.raises(ValueError):
        await notify_mod.notify("sms", "x", "y")
    await notify_mod.notify("inapp", "a", "b", None)
    rows = await db.admin_q("SELECT biz_ref FROM notification")
    assert rows[0]["biz_ref"] is None


# --------------------------------------------------------------------------- #
# R1c 同 biz_ref 24h 未读去重
# --------------------------------------------------------------------------- #
async def test_notify_dedup_same_ref_unread_24h(db_conn):  # noqa: ARG001
    n1 = await notify_mod.notify("inapp", "t", "b", {"type": "review", "id": 42})
    n2 = await notify_mod.notify("inapp", "t", "b", {"type": "review", "id": 42})
    assert n1 == n2
    rows = await db.admin_q("SELECT COUNT(*) c FROM notification")
    assert rows[0]["c"] == 1


async def test_notify_dedup_not_across_diff_id_or_read_or_window(db_conn):  # noqa: ARG001
    # 不同 id → 新行
    await notify_mod.notify("inapp", "t", "b", {"type": "review", "id": 1})
    n2 = await notify_mod.notify("inapp", "t", "b", {"type": "review", "id": 2})
    assert n2 is not None and n2 > 1
    # 既有未读置为已读 → 去重失效，可加行
    first = (await db.admin_q("SELECT id FROM notification ORDER BY id"))[0]["id"]
    await db.admin_execute(
        "UPDATE notification SET read_at=?, status='read' WHERE id=?",
        (datetime.now(timezone.utc).strftime(_ISO), first),
    )
    n3 = await notify_mod.notify("inapp", "t", "b", {"type": "review", "id": 1})
    assert n3 != first
    assert len(await db.admin_q("SELECT id FROM notification")) == 3
    # created_at 超出 24h 窗 → 不去重（行置回未读态）
    old = (await db.admin_q("SELECT id FROM notification ORDER BY id"))[0]["id"]
    stale = (datetime.now(timezone.utc) - timedelta(hours=25)).strftime(_ISO)
    await db.admin_execute(
        "UPDATE notification SET read_at=NULL, status='unread', created_at=? WHERE id=?",
        (stale, old),
    )
    n4 = await notify_mod.notify("inapp", "t", "b", {"type": "review", "id": 1})
    assert n4 != old


# --------------------------------------------------------------------------- #
# R2 GET /notifications
# --------------------------------------------------------------------------- #
async def test_list_notifications_filters_and_unread_count(db_conn):  # noqa: ARG001
    a = await notify_mod.notify("inapp", "一", "b1", {"type": "review", "id": 1})
    await notify_mod.notify("webpush", "二", "b2", None)
    await notify_mod.notify("inapp", "三", "b3", {"type": "media", "id": 1})
    await db.admin_execute(
        "UPDATE notification SET status='read', read_at=? WHERE id=?",
        (datetime.now(timezone.utc).strftime(_ISO), a),
    )
    out = await notifications_service.list_notifications("all")
    assert out["unread_count"] == 2
    assert len(out["items"]) == 3
    # 倒序（后写的在前）
    assert out["items"][0]["title"] == "三"
    # 七字段严格（契约 §10）
    assert set(out["items"][0].keys()) == {
        "notification_id", "channel", "title", "body", "status", "biz_ref", "created_at",
    }
    unread = await notifications_service.list_notifications("unread")
    assert [i["title"] for i in unread["items"]] == ["三", "二"]
    read = await notifications_service.list_notifications("read")
    assert [i["title"] for i in read["items"]] == ["一"]
    with pytest.raises(Exception):  # noqa: B017 — AppError #1 服务直调防线
        await notifications_service.list_notifications("weird")


async def test_router_contract_surface(client: TestClient):  # noqa: ARG001
    res = client.get("/api/v1/notifications?status=all")
    assert res.status_code == 200
    body = res.json()
    assert set(body.keys()) == {"items", "unread_count"}
    assert body["items"] == [] and body["unread_count"] == 0
    nid = client.portal.call(notify_mod.notify, "inapp", "有", "体", None)
    body = client.get("/api/v1/notifications?status=unread").json()
    assert body["unread_count"] == 1 and len(body["items"]) == 1
    assert body["items"][0]["notification_id"] == nid
    res = client.post("/api/v1/notifications/999/read")
    assert res.status_code == 404
    assert res.json()["code"] == "RESOURCE_NOT_FOUND"
    res = client.post(f"/api/v1/notifications/{nid}/read")
    assert res.status_code == 204
    # 幂等：二次仍 204，未读归零
    res = client.post(f"/api/v1/notifications/{nid}/read")
    assert res.status_code == 204
    assert client.get("/api/v1/notifications?status=unread").json()["unread_count"] == 0
    # BUG-003 方案 A 契约面证据：response_model=NotificationsOut 接活（schema.py 不再死代码）——
    # biz_ref=None 行按 exclude_none 省略键；带位行恰七字段且 {type,id} 反序列化形态
    nid2 = client.portal.call(
        notify_mod.notify, "inapp", "带位", "体", {"type": "review", "id": 3}
    )
    body2 = client.get("/api/v1/notifications?status=all").json()
    assert set(body2["items"][0].keys()) == {
        "notification_id", "channel", "title", "body", "status", "biz_ref", "created_at",
    }
    no_ref = next(i for i in body2["items"] if i["notification_id"] == nid)
    assert "biz_ref" not in no_ref  # exclude_none 口径：可省略键不出现
    with_ref = next(i for i in body2["items"] if i["notification_id"] == nid2)
    assert with_ref["biz_ref"] == {"type": "review", "id": 3}


async def test_read_idempotent_via_service(db_conn):  # noqa: ARG001
    nid = await notify_mod.notify("inapp", "r", "b", None)
    await notifications_service.mark_read(nid)
    await notifications_service.mark_read(nid)  # 二次幂等（不抛错；行单数）
    rows = await db.admin_q("SELECT status, read_at FROM notification")
    assert rows[0]["status"] == "read"
    assert len(rows) == 1


async def test_no_read_all_route(client: TestClient):  # noqa: ARG001
    """验收：无 read-all 路由（路由表断言）。"""
    # fastapi 0.162+ include_router 走 _IncludedRouter 惰性包装，app.router.routes
    # 不再平铺 APIRoute → 用官方展平 API iter_route_contexts 内省（断言语义不变）
    routes = [
        (ctx.path, tuple(sorted(ctx.methods or ())))
        for ctx in iter_route_contexts(main_mod.app.router.routes)
        if isinstance(ctx.original_route, APIRoute)
        and ctx.path is not None
        and "/notifications" in ctx.path
    ]
    assert ("/api/v1/notifications", ("GET",)) in routes
    assert ("/api/v1/notifications/{notification_id}/read", ("POST",)) in routes
    assert len(routes) == 2  # 契约 §10 站内两端点；批量已读=前端逐条循环（T-095）
    joined = " ".join(p for p, _ in routes)
    assert "read-all" not in joined and "read_all" not in joined
    res = client.post("/api/v1/notifications/read-all")
    # 契约外端点不存在：落 SPA 静态兜底 → 405（T-011 同形态），均非 2xx 受理
    assert res.status_code in (404, 405)


# --------------------------------------------------------------------------- #
# R4a/R4b 钩子与 job 终态接线
# --------------------------------------------------------------------------- #
async def test_hook_review_due_notifies_and_dedups(db_conn):  # noqa: ARG001
    await hooks.emit_review_due({"lp_id": 11, "title": "位运算", "review_task_id": 33})
    rows = await db.admin_q("SELECT channel,title,status,biz_ref FROM notification")
    assert len(rows) == 1
    assert rows[0]["channel"] == "inapp" and rows[0]["status"] == "unread"
    assert json.loads(rows[0]["biz_ref"]) == {"type": "review", "id": 33}
    assert rows[0]["title"] == "到复习时间了"
    # 同一任务重复 emit（dispatch 重扫场景）→ notify 去重不加行
    await hooks.emit_review_due({"lp_id": 11, "title": "位运算", "review_task_id": 33})
    assert len(await db.admin_q("SELECT id FROM notification")) == 1


async def test_job_outcome_decompose_done_and_failed(db_conn):  # noqa: ARG001
    cur = await db.admin_execute(
        "INSERT INTO goal (user_id, description, source_text, created_at) VALUES (1,'学会四则运算','',?)",
        (NOW,),
    )
    goal_id = cur.lastrowid
    await notify_mod.notify_job_outcome("decompose", {"goal_id": goal_id}, failed=False)
    rows = await db.admin_q("SELECT id,title,body,biz_ref FROM notification")
    assert len(rows) == 1
    assert rows[0]["title"] == "计划生成好了"
    assert "四则运算" in rows[0]["body"]
    assert json.loads(rows[0]["biz_ref"]) == {"type": "decompose", "id": goal_id}
    # 同 biz_ref 未读 24h：随后 failed 事件被去重（返回既有 id，不加行）
    n2 = await notify_mod.notify_job_outcome("decompose", {"goal_id": goal_id}, failed=True)
    assert n2 == int(rows[0]["id"])
    assert len(await db.admin_q("SELECT id FROM notification")) == 1
    # 失败路径独立目标（无前置 done 行）→ 失败文案一条
    cur2 = await db.admin_execute(
        "INSERT INTO goal (user_id, description, source_text, created_at) VALUES (1,'学会函数','',?)",
        (NOW,),
    )
    await notify_mod.notify_job_outcome("decompose", {"goal_id": cur2.lastrowid}, failed=True)
    allrows = await db.admin_q("SELECT title,biz_ref FROM notification ORDER BY id")
    assert len(allrows) == 2
    assert allrows[1]["title"] == "计划生成失败，可点重试"
    assert json.loads(allrows[1]["biz_ref"]) == {"type": "decompose", "id": cur2.lastrowid}


async def test_job_outcome_media_dedup_same_lp(db_conn):  # noqa: ARG001
    """三媒体类型共用 biz_ref {media, lp_id} → 24h 未读去重：同小点折一条。"""
    lp = await make_lp("学习中")
    await notify_mod.notify_job_outcome("gen_text", {"lp_id": lp}, failed=False)
    await notify_mod.notify_job_outcome("gen_video", {"lp_id": lp}, failed=False)
    await notify_mod.notify_job_outcome("gen_animation", {"lp_id": lp}, failed=False)
    rows = await db.admin_q("SELECT title,body,biz_ref FROM notification ORDER BY id")
    assert len(rows) == 1  # R1c 去重实效
    assert json.loads(rows[0]["biz_ref"]) == {"type": "media", "id": lp}
    assert "讲解原文就绪" in rows[0]["title"]
    assert "学习页" in rows[0]["body"]
    # 已读后再次完成 → 允许新一条
    await db.admin_execute(
        "UPDATE notification SET status='read', read_at=? WHERE id=1",
        (datetime.now(timezone.utc).strftime(_ISO),),
    )
    await notify_mod.notify_job_outcome("gen_video", {"lp_id": lp}, failed=False)
    assert len(await db.admin_q("SELECT id FROM notification")) == 2


async def test_job_outcome_whitelist_irrelevant_jobs_silent(db_conn):  # noqa: ARG001
    await notify_mod.notify_job_outcome("parse_doc", {"doc_id": 1}, failed=False)
    await notify_mod.notify_job_outcome("review_dispatch", {}, failed=True)
    assert len(await db.admin_q("SELECT id FROM notification")) == 0


async def test_worker_terminal_failure_wires_notification(db_conn):  # noqa: ARG001
    """规则 4b 集成：假任务 4 连败（runs>3 → 终态 failed）→ decompose 通知行。"""
    cur = await db.admin_execute(
        "INSERT INTO goal (user_id, description, source_text, created_at) VALUES (1,'终态触发','',?)",
        (NOW,),
    )
    goal_id = cur.lastrowid

    async def always_fail(job_id: int, payload: object) -> None:
        raise RuntimeError("boom")

    original = worker.TASKS.get("decompose")
    worker.TASKS["decompose"] = always_fail
    try:
        job_id = await queue.enqueue("decompose", {"goal_id": goal_id})
        await db.admin_execute("UPDATE job_task SET runs=4 WHERE id=?", (job_id,))
        await worker._run_one(
            {"id": job_id, "type": "decompose", "payload": json.dumps({"goal_id": goal_id})}
        )
    finally:
        if original is None:
            worker.TASKS.pop("decompose", None)
        else:
            worker.TASKS["decompose"] = original
    job = (await db.admin_q("SELECT status, last_error FROM job_task WHERE id=?", (job_id,)))[0]
    assert job["status"] == "failed"
    rows = await db.admin_q("SELECT title,biz_ref FROM notification")
    assert len(rows) == 1
    assert json.loads(rows[0]["biz_ref"]) == {"type": "decompose", "id": goal_id}


async def test_worker_success_wires_notification_once(db_conn):  # noqa: ARG001
    """done 接线：假任务成功一次 → 恰一条通知（媒体白名单之外的类型静默）。"""
    cur = await db.admin_execute(
        "INSERT INTO goal (user_id, description, source_text, created_at) VALUES (1,'done 接线','',?)",
        (NOW,),
    )
    goal_id = cur.lastrowid

    async def ok(job_id: int, payload: object) -> None:
        return None

    original = worker.TASKS.get("decompose")
    worker.TASKS["decompose"] = ok
    try:
        job_id = await queue.enqueue("decompose", {"goal_id": goal_id})
        await worker._run_one(
            {"id": job_id, "type": "decompose", "payload": json.dumps({"goal_id": goal_id})}
        )
    finally:
        if original is None:
            worker.TASKS.pop("decompose", None)
        else:
            worker.TASKS["decompose"] = original
    assert len(await db.admin_q("SELECT id FROM notification")) == 1
