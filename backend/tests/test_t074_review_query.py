"""T-074 复习查询 API 单测（07-review-domain.md）。

映射表（任务→用例落点）：
- rule 1 due 过滤：today（上海历日语义，同 T-061 口径）/overdue（due_at<now）/all；
  默认 today；非法值 → 422 #1（Literal 管网）；done 语义不进列表（B17）。
- rule 2 upcoming：恰 7 天窗口 [now, +7d]，items:[{lp_id,title,due_at}]（items 键非裸数组）。
- 响应键组契约逐字段一致（items/嵌套 lp 三键）；规则 3 做题面摘要不在 items
  （契约 §8 无 brief 字段；答题经 T-075 复用 lesson 面）。
- 验收 3：软删 lp/kp 的任务不返回（JOIN 软删过滤）。
- 无数据 → items=[]（rule 4，非 404）；排序恒 due_at 升序。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db
from app.modules.review import service as review_service
from tests.conftest import NOW, make_lp
from tests.test_t072_review_dispatch import _mini

K = {"review_task_id", "lp", "due_at", "baseline_interval", "ai_adjust"}
LPK = {"lp_id", "title", "kb_id"}


async def _mk_task(lp_id: int, *, due: str, interval: str = "5m", done: bool = False) -> int:
    return int(
        await db.scalar(
            "INSERT INTO review_task (user_id, lp_id, due_at, baseline_interval, ai_adjust, "
            "status, result, created_at, completed_at, deleted_at) "
            "VALUES (:user_id, :lp, :due, :iv, 1.0, :st, :re, :now, :done_at, NULL) RETURNING id",
            {
                "lp": lp_id,
                "due": due,
                "iv": interval,
                "st": "done" if done else "pending",
                "re": "kept" if done else None,
                "now": NOW,
                "done_at": NOW if done else None,
            },
        )
    )


async def _ids(due) -> list[int]:
    out = await review_service.list_tasks(due)
    return [i["review_task_id"] for i in out["items"]]


# --------------------------------------------------------------------------- #
# rule 1：due 语义过滤
# --------------------------------------------------------------------------- #


async def test_due_filters_and_default(db_conn):
    past = await make_lp("需复习")
    rid_past = await _mk_task(past, due=_mini(-3600))
    done_lp = await make_lp("需复习")
    rid_done = await _mk_task(done_lp, due=_mini(-10), done=True)  # done 不进列表（B17）

    assert await _ids("overdue") == [rid_past]
    alls = await _ids("all")
    assert rid_past in alls and rid_done not in alls
    today = set(await _ids("today"))
    assert today <= set(alls)  # today ⊆ pending 全集（窗口重算保跨夜正确）
    out_default = await review_service.list_tasks()
    assert [i["review_task_id"] for i in out_default["items"]] == await _ids("today")


async def test_items_contract_shape(db_conn):
    lp = await make_lp("需复习")
    rid = await _mk_task(lp, due=_mini(3600))
    out = await review_service.list_tasks("all")
    assert rid in [i["review_task_id"] for i in out["items"]]
    item = next(i for i in out["items"] if i["review_task_id"] == rid)
    assert set(item.keys()) == K
    assert set(item["lp"].keys()) == LPK
    assert item["lp"]["lp_id"] == lp and item["lp"]["title"] == "lp-t"
    assert "brief" not in item["lp"] and "mastery" not in item
    assert item["baseline_interval"] == "5m" and item["ai_adjust"] == 1.0
    dues = [i["due_at"] for i in out["items"]]
    assert dues == sorted(dues)


# --------------------------------------------------------------------------- #
# rule 2：upcoming 恰 7 天
# --------------------------------------------------------------------------- #


async def test_upcoming_seven_day_window(db_conn):
    lp = await make_lp("需复习")
    await _mk_task(lp, due=_mini(2 * 3600))  # +2h ∈ [now, +7d]
    lp2 = await make_lp("需复习")
    await _mk_task(lp2, due=_mini(8 * 86400))  # +8d 超窗
    lp3 = await make_lp("需复习")
    await _mk_task(lp3, due=_mini(-30))  # 已逾期（不在未来窗口）
    out = await review_service.upcoming()
    assert set(out.keys()) == {"items"}
    lps = [i["lp_id"] for i in out["items"]]
    assert lps == [lp]
    item = out["items"][0]
    assert set(item.keys()) == {"lp_id", "title", "due_at"}
    # 软删 lp 不进 upcoming（验收 3）
    await db.execute(
        "UPDATE learning_point SET deleted_at=:now WHERE id = :lp AND user_id = :user_id",
        {"now": NOW, "lp": lp},
    )
    assert await review_service.upcoming() == {"items": []}


# --------------------------------------------------------------------------- #
# rule 4：无数据空数组
# --------------------------------------------------------------------------- #


async def test_empty_items_two_surfaces(db_conn):
    lp = await make_lp("需复习")  # noqa: F841 —— 建链但无任务
    assert await review_service.list_tasks("all") == {"items": []}
    assert await review_service.upcoming() == {"items": []}


# --------------------------------------------------------------------------- #
# 端点面：路由形状 + 422 非法 due
# --------------------------------------------------------------------------- #


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t074.db")
    with TestClient(main_mod.app) as c:
        yield c


def test_endpoints_shape_and_invalid_due(client: TestClient):
    async def build():
        lp = await make_lp("需复习")
        await _mk_task(lp, due=_mini(3600))
        return lp

    lp = client.portal.call(build)
    r = client.get("/api/v1/reviews/upcoming")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"items"}
    assert body["items"] and set(body["items"][0].keys()) == {"lp_id", "title", "due_at"}
    assert body["items"][0]["lp_id"] == lp
    r = client.get("/api/v1/reviews")
    assert r.status_code == 200 and set(r.json().keys()) == {"items"}
    r = client.get("/api/v1/reviews", params={"due": "all"})
    assert r.status_code == 200
    r = client.get("/api/v1/reviews", params={"due": "weird"})
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
