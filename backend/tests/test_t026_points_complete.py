"""T-026 points/complete 测试（02-ding-domain.md T-026 验收三条+规则分支）。

验收：学习中→待检；其余五态→409 #29 状态不变（含已掌握反向不发生）；
规则 3 缺省 study_seconds=est×60；钩子 on_lp_completed 仅在成功迁移时调用。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db
from app.modules.points import service as points_service

NOW = "2026-10-19T08:00:00Z"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t026.db")
    with TestClient(main_mod.app) as c:
        yield c


@pytest.fixture()
def hook_calls(monkeypatch: pytest.MonkeyPatch):
    """替换 on_lp_completed 为空记录（T-061 起为 hooks 转发、屏蔽真实落账）。"""
    calls: list[tuple[int, int]] = []

    async def spy(lp_id: int, minutes: int) -> None:
        calls.append((lp_id, minutes))

    monkeypatch.setattr(points_service, "on_lp_completed", spy)
    return calls


async def _seed_lp(status: str, est: int = 5) -> int:
    kb = await db.q_one(
        "INSERT INTO knowledge_base (user_id, name, created_at) VALUES (:user_id, :n, :now) RETURNING id",
        {"n": f"kb-{status}", "now": NOW},
    )
    kp = await db.q_one(
        "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
        "VALUES (:user_id, :kb, 'p', 's', 1, :now) RETURNING id",
        {"kb": kb["id"], "now": NOW},
    )
    lp = await db.q_one(
        "INSERT INTO learning_point (user_id, kp_id, title, est_minutes, status, order_index, created_at) "
        "VALUES (:user_id, :kp, 'lp-t', :est, :st, 1, :now) RETURNING id",
        {"kp": kp["id"], "est": est, "st": status, "now": NOW},
    )
    return lp["id"]


async def _lp_row(lp_id: int) -> Any:
    return await db.q_one(
        "SELECT status, updated_at FROM learning_point WHERE id = :lp AND user_id = :user_id",
        {"lp": lp_id},
    )


def test_complete_from_studying(client: TestClient, hook_calls: list):
    """验收 1：学习中 complete → 待检；body study_seconds 为准（规则 3）。"""

    async def seed() -> int:
        return await _seed_lp("学习中", est=5)

    lp_id = client.portal.call(seed)
    resp = client.post(f"/api/v1/points/{lp_id}/complete", json={"study_seconds": 600})
    assert resp.status_code == 200
    assert resp.json() == {"lp_id": lp_id, "status": "待检"}

    async def check() -> Any:
        return await _lp_row(lp_id)

    row = client.portal.call(check)
    assert row["status"] == "待检"
    assert row["updated_at"] is not None
    assert hook_calls == [(lp_id, 10)]  # 600s → 10min


def test_default_seconds_uses_est(client: TestClient, hook_calls: list):
    """规则 3：缺省 study_seconds=est_minutes×60 → minutes=est。"""

    async def seed() -> int:
        return await _seed_lp("学习中", est=8)

    lp_id = client.portal.call(seed)
    resp = client.post(f"/api/v1/points/{lp_id}/complete", json={})
    assert resp.status_code == 200
    assert hook_calls == [(lp_id, 8)]


@pytest.mark.parametrize(
    "status",
    ["未学", "待检", "检中", "已掌握", "需复习"],
)
def test_non_studying_all_409(client: TestClient, hook_calls: list, status: str):
    """验收 2/3：status≠学习中一律 409 #29，状态不变（已掌握→待检 反向不发生，B3 无两跳）。"""

    async def seed() -> int:
        return await _seed_lp(status)

    lp_id = client.portal.call(seed)
    resp = client.post(f"/api/v1/points/{lp_id}/complete", json={"study_seconds": 60})
    assert resp.status_code == 409
    body = resp.json()
    assert body["code"] == "INVALID_STATE_TRANSITION"
    assert body["details"] == {"lp_id": lp_id, "from": status, "to": "待检"}

    async def check() -> Any:
        return await _lp_row(lp_id)

    assert client.portal.call(check)["status"] == status
    assert hook_calls == []  # 失败迁移不触发时长汇总


def test_second_complete_is_409(client: TestClient, hook_calls: list):
    """B3 修正：无 200 幂等——成功后再 complete（当前=待检）→ 409 #29，计数不+2。"""

    async def seed() -> int:
        return await _seed_lp("学习中")

    lp_id = client.portal.call(seed)
    assert client.post(f"/api/v1/points/{lp_id}/complete", json={"study_seconds": 120}).status_code == 200
    resp = client.post(f"/api/v1/points/{lp_id}/complete", json={"study_seconds": 120})
    assert resp.status_code == 409
    assert hook_calls == [(lp_id, 2)]


def test_unknown_lp_404(client: TestClient):
    resp = client.post("/api/v1/points/99999/complete", json={"study_seconds": 60})
    assert resp.status_code == 404
    assert resp.json()["code"] == "LP_NOT_FOUND"


def test_negative_seconds_422(client: TestClient, hook_calls: list):
    """study_seconds 负值→422 #1（全局参数校验口径），不发迁移。"""

    async def seed() -> int:
        return await _seed_lp("学习中")

    lp_id = client.portal.call(seed)
    resp = client.post(f"/api/v1/points/{lp_id}/complete", json={"study_seconds": -1})
    assert resp.status_code == 422
    assert resp.json()["code"] == "VALIDATION_ERROR"

    async def check() -> Any:
        return await _lp_row(lp_id)

    assert client.portal.call(check)["status"] == "学习中"
    assert hook_calls == []


def test_soft_deleted_lp_404(client: TestClient, hook_calls: list):
    """软删小点视同不存在→#30（状态机口径：deleted_at IS NULL 过滤）。"""

    async def seed() -> int:
        lp_id = await _seed_lp("学习中")
        await db.execute(
            "UPDATE learning_point SET deleted_at = :now WHERE id = :lp AND user_id = :user_id",
            {"lp": lp_id, "now": NOW},
        )
        return lp_id

    lp_id = client.portal.call(seed)
    resp = client.post(f"/api/v1/points/{lp_id}/complete", json={"study_seconds": 60})
    assert resp.status_code == 404
    assert resp.json()["code"] == "LP_NOT_FOUND"
