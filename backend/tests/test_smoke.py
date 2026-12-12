"""T-014 冒烟：一条链跑通骨架出口（迁移→建号→/me→错误格式→job enqueue/claim 一轮）。

与逐域单测不同，本测试只真启 app（TestClient lifespan：VAPID/迁移/建号/worker 全活），
验证 scaffold 装配本身；不写业务（边界）。job 轮次经真 worker 领取执行。
"""
from __future__ import annotations

import time

from fastapi.testclient import TestClient

from app.jobs import queue
from app.jobs.worker import TASKS, register


async def _noop(job_id: int, payload: object) -> None:
    return None


async def _enqueue_probe() -> int:
    return await queue.enqueue("smoke_probe")


def test_smoke_full_stack(tmp_path, monkeypatch) -> None:
    # 根因隔离（REGISTRY 2026-10-19 教训闭环）：lifespan 默认开真实库 data/aistudy.db，
    # 测试 enqueue 的 smoke_probe 会留在真库——测试内 register 随 finally 注销后，常驻
    # 生产 worker 领取即"未注册任务类型"失败→退避重试堆积（实测残留 99 行）。改打 tmp 库。
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "smoke.db")
    register("smoke_probe", _noop)  # 真 worker 每 tick 领取任意 pending；no-op 保证 done
    try:
        with TestClient(app_module()) as client:
            # 1) 启动=迁移+建号（lifespan）；GET /me 返回契约四字段（首访建号幂等副作用，一.16 已文档化）
            me = client.get("/api/v1/me")
            assert me.status_code == 200
            body = me.json()
            assert body["user_id"] == 1
            assert {"user_id", "nickname", "level", "created_at"} <= set(body.keys())

            # 2) 错误格式统一 {code,message,details}（T-006）
            missing = client.get("/api/v1/__smoke_missing__")
            assert missing.status_code == 404
            err = missing.json()
            assert set(err.keys()) == {"code", "message", "details"}
            assert err["code"] == "RESOURCE_NOT_FOUND"
            assert "message" in err and err["message"]

            # 3) job enqueue→真 worker claim→done 一轮（T-008）；状态经 GET /jobs/{id} 观察
            jid = client.portal.call(_enqueue_probe)  # type: ignore[union-attr]
            status = ""
            deadline = time.time() + 10
            while time.time() < deadline:
                job = client.get(f"/api/v1/jobs/{jid}")
                assert job.status_code == 200
                status = job.json()["status"]
                if status == "done":
                    break
                time.sleep(0.1)
            assert status == "done", f"job 未在 10s 内经 worker 领取执行完（最后状态 {status}）"

            # 4) SSE 通道与 VAPID 下发端点在挂载表内（骨架面可寻址）
            assert client.get("/api/v1/push/vapid-public-key").status_code == 200
    finally:
        TASKS.pop("smoke_probe", None)


def app_module():
    from app.main import app

    return app
