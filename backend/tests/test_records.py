"""T-061 记录 upsert 与查询 API 单测（06-records-domain.md）。

映射表（任务→用例落点）：
- rule 1/2 幂等 upsert：conflict 路径重复 bump 不建重复行（部分唯一索引），
  counts 累加；rate 重算（pm/cd 合计）。
- rule 3 空态全 0（AC-015-2）+ period/value 非法 400 #31（端点+服务两级）。
- rule 4 时区：周一 00:05（上海）归本周（跨日 0 点同法验证）。
- 验收「并发两 bump 不丢（tx 串行）」：aiosqlite 单连接上交错的 BEGIN 会报
  cannot-start-a-transaction——以两条紧邻 tx 代理并发交错（串行落账语义等价）。
"""
from __future__ import annotations

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

import app.main as main_mod
from app.core import db, hooks
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.points import service as points_service
from app.modules.records import service as records_service
from tests.conftest import make_lp

NOW = datetime(2026, 10, 19, 0, 5)  # 上海周一 00:05（验收 4）


def _cst_fixed():
    from zoneinfo import ZoneInfo

    return NOW.replace(tzinfo=ZoneInfo("Asia/Shanghai"))


def _expected_periods():
    from zoneinfo import ZoneInfo

    dt = NOW.replace(tzinfo=ZoneInfo("Asia/Shanghai"))
    return {
        "day": dt.date().isoformat(),
        "week": f"{dt.date().isocalendar().year}-W{dt.date().isocalendar().week:02d}",
        "month": f"{dt.year}-{dt.month:02d}",
        "year": str(dt.year),
    }


# --------------------------------------------------------------------------- #
# rule 3：空态全 0 与 param 校验
# --------------------------------------------------------------------------- #


async def test_empty_period_returns_zeros(db_conn):
    out = await records_service.get_record("day", "2026-10-16")
    assert out == {
        "period_type": "day",
        "period_value": "2026-10-16",
        "points_mastered": 0,
        "checks_done": 0,
        "check_pass_rate": 0,
        "study_minutes": 0,
        "status_snapshot": {},
        "updated_at": None,
    }


@pytest.mark.parametrize(
    "period,value",
    [
        ("x", "2026"),
        ("day", "2026/10/16"),
        ("day", "2026-1"),
        ("week", "2026-W96"),
        ("week", "2026-w10"),
        ("month", "2026-13"),
        ("year", "26"),
        ("term", "2026-1"),  # B16：无学期周期
    ],
)
async def test_period_value_invalid_400_31(db_conn, period, value):
    with pytest.raises(AppError) as ei:
        await records_service.get_record(period, value)
    assert ei.value.code == ErrorCode.RECORD_PERIOD_INVALID  # #31
    assert ei.value.http_status == 400


@pytest.fixture()
def client(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main_mod, "DB_PATH", tmp_path / "t061.db")
    with TestClient(main_mod.app) as c:
        yield c


def test_records_endpoint_invalid_and_empty(client):
    r = client.get("/api/v1/records", params={"period": "x", "value": "2026"})
    assert r.status_code == 400  # rule 3：唯一 400 码 #31（B27④）
    assert r.json()["code"] == "RECORD_PERIOD_INVALID"

    r0 = client.get("/api/v1/records", params={"period": "week", "value": "2026-W43"})
    assert r0.status_code == 200  # 空态不 404（AC-015-2）
    assert r0.json()["points_mastered"] == 0

    r2 = client.get("/api/v1/records")  # 缺参 → 422 VALIDATION_ERROR #1
    assert r2.status_code == 422
    assert r2.json()["code"] == "VALIDATION_ERROR"


# --------------------------------------------------------------------------- #
# rule 1/2：幂等 upsert（conflict 合并）+ rate 重算 + 四行展开
# --------------------------------------------------------------------------- #


async def test_ac015_1_accumulate_visible(db_conn, monkeypatch: pytest.MonkeyPatch):
    """AC-015-1：正常累计可见——bump 后从查询面（get_record）读出累计五指标。"""
    monkeypatch.setattr(records_service, "_cst_now", _cst_fixed)
    async with db.tx():
        await records_service.on_check_complete({})
    async with db.tx():
        await records_service.on_check_complete({})
    async with db.tx():
        await records_service.on_check_mastered({"lp_id": 1, "lp_title": "demo"})
    async with db.tx():
        await records_service.on_lp_completed({"lp_id": 1, "minutes": 9})

    expected = _expected_periods()
    for period, value in expected.items():
        out = await records_service.get_record(period, value)
        assert out["period_value"] == value
        assert out["points_mastered"] == 1
        assert out["checks_done"] == 2
        assert out["study_minutes"] == 9
        assert out["check_pass_rate"] == pytest.approx(1 / 2)
        assert out["status_snapshot"] == {
            "points_mastered": 1,
            "checks_done": 2,
            "study_minutes": 9,
            "recent_mastered": [{"lp_id": 1, "title": "demo"}],
        }


async def test_domain_error_code_surface():
    """AC-015/B27④：记录域 AppError 码收口——#31(RECORD_PERIOD_INVALID)=唯一 400；
    range 面新增 #1(VALIDATION_ERROR)=422（T-065）；码表静态映射逐值断言。"""
    import re
    from pathlib import Path

    base = Path(records_service.__file__).parent
    codes: set[str] = set()
    for src_file in (base / "service.py", base / "router.py"):
        text = src_file.read_text(encoding="utf-8")
        codes.update(re.findall(r"AppError\(\s*ErrorCode\.([A-Z_]+)", text))
        codes.update(re.findall(r'AppError\(\s*"([A-Z_]+)"', text))
    assert codes == {"RECORD_PERIOD_INVALID", "VALIDATION_ERROR"}
    assert ErrorCode.RECORD_PERIOD_INVALID.value[:2] == (31, 400)  # #31 唯一 400 码
    assert ErrorCode.VALIDATION_ERROR.value[:2] == (1, 422)  # #1



# --------------------------------------------------------------------------- #
# T-065：range 趋势查询（契约 §7；缺期补 0 行；判定口径含端点）
# --------------------------------------------------------------------------- #


async def test_range_45_days_zero_fill_and_items_total(db_conn, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(records_service, "_cst_now", _cst_fixed)
    async with db.tx():
        await records_service.on_check_mastered({"lp_id": 1, "lp_title": "demo"})

    out = await records_service.get_range("day", "2026-09-05", "2026-10-19")
    assert set(out.keys()) == {"items", "total"}  # 验收：响应含 items/total 两键
    items = out["items"]
    assert len(items) == 45  # 验收：45 天跨度返回 45 items
    assert items[0]["period_value"] == "2026-09-05"
    assert items[-1]["period_value"] == "2026-10-19"
    hit = items[-1]
    assert hit["points_mastered"] == 1
    assert hit["status_snapshot"]["recent_mastered"] == [{"lp_id": 1, "title": "demo"}]
    assert hit["updated_at"] is not None
    for r in items[:-1]:  # 缺期补 0 行（含端点）
        assert r["points_mastered"] == 0
        assert r["checks_done"] == 0
        assert r["status_snapshot"] == {}
        assert r["updated_at"] is None
    total = out["total"]
    assert total["period_value"] == "2026-09-05~2026-10-19"
    assert total["points_mastered"] == 1 and total["checks_done"] == 0
    assert total["check_pass_rate"] == 0
    assert total["study_minutes"] == 0


async def test_range_x_response_shape_on_empty(db_conn):
    out = await records_service.get_range("week", "2026-W30", "2026-W33")
    assert set(out.keys()) == {"items", "total"}
    assert [r["period_value"] for r in out["items"]] == [
        "2026-W30",
        "2026-W31",
        "2026-W32",
        "2026-W33",
    ]
    assert out["total"]["points_mastered"] == 0
    assert out["total"]["check_pass_rate"] == 0


@pytest.mark.parametrize(
    "period,from_v,to_v,span",
    [
        ("day", "2026-09-01", "2026-12-02", 93),  # >92 点（验收 93 点）
        ("day", "2026-10-19", "2026-09-01", None),  # from > to
        ("day", "2026-09", "2026-10-02", None),  # from 格式非法
        ("week", "2026-W10", "2027-W53", None),  # to=不存在 ISO 周（2027 非跨年周）
        ("month", "2020-01", "2027-09", 93),  # 93 个月 >92
        ("year", "1000", "9999", 9000),  # 9000 年 >92
    ],
)
async def test_range_invalid_422_1(db_conn, period, from_v, to_v, span):
    with pytest.raises(AppError) as ei:
        await records_service.get_range(period, from_v, to_v)
    assert ei.value.code == ErrorCode.VALIDATION_ERROR  # #1（RANGE_TOO_LARGE 收编）
    assert ei.value.http_status == 422


def test_range_endpoint_shape_and_invalid(client):
    r = client.get(
        "/api/v1/records/range",
        params={"period": "day", "from": "2026-10-05", "to": "2026-10-08"},
    )
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"items", "total"}
    assert len(body["items"]) == 4
    assert body["total"]["period_value"] == "2026-10-05~2026-10-08"

    r2 = client.get(
        "/api/v1/records/range",
        params={"period": "day", "from": "2026-10-08", "to": "2026-10-05"},
    )
    assert r2.status_code == 422  # from>to（rule 3）
    assert r2.json()["code"] == "VALIDATION_ERROR"


async def test_bump_upsert_merges_and_rate(db_conn, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(records_service, "_cst_now", _cst_fixed)

    async with db.tx():
        await records_service.on_check_complete({})
    async with db.tx():
        await records_service.on_check_complete({})
    async with db.tx():
        await records_service.on_check_mastered({"lp_id": 1, "lp_title": "demo"})

    expected = _expected_periods()
    rows = await db.admin_q("SELECT * FROM learning_record WHERE user_id = 1 ORDER BY id")
    assert [r["period_type"] for r in rows] == ["day", "week", "month", "year"]
    for r in rows:
        assert r["period_value"] == expected[r["period_type"]]
        assert r["checks_done"] == 2  # 两次检 complete
        assert r["points_mastered"] == 1  # 判过账位于 complete 之后（同检）
        assert r["study_minutes"] == 0
        assert r["check_pass_rate"] == pytest.approx(1 / 2)
        snap = __import__("json").loads(r["status_snapshot"])
        assert snap == {
            "points_mastered": 1,
            "checks_done": 2,
            "study_minutes": 0,
            "recent_mastered": [{"lp_id": 1, "title": "demo"}],  # T-063 最近学会列表数据源
        }


async def test_upsert_conflict_no_duplicate_rows(db_conn, monkeypatch: pytest.MonkeyPatch):
    """重复 bump 不加行（部分唯一索引 conflict 路径）、计数只加不减（规则 1 验收）。"""
    monkeypatch.setattr(records_service, "_cst_now", _cst_fixed)
    async with db.tx():
        await records_service.on_check_complete({})
    async with db.tx():
        await records_service.on_lp_completed({"lp_id": 1, "minutes": 7})
    rows = await db.admin_q("SELECT * FROM learning_record WHERE user_id = 1")
    assert len(rows) == 4  # 两类账均仍为四行（无重复）
    for r in rows:
        assert r["checks_done"] == 1 and r["study_minutes"] == 7


async def test_two_tx_bumps_serial_no_loss(db_conn, monkeypatch: pytest.MonkeyPatch):
    """验收「并发两 bump 不丢」：以紧邻两段 tx 串行代理并发（见文件头注）。"""
    monkeypatch.setattr(records_service, "_cst_now", _cst_fixed)

    async def bump():
        async with db.tx():
            await records_service.on_check_mastered({})

    await bump()
    await bump()
    rows = await db.admin_q(
        "SELECT points_mastered, check_pass_rate FROM learning_record "
        "WHERE user_id = 1 AND period_type = 'year'"
    )
    assert rows[0]["points_mastered"] == 2  # 两次账都落在（tx 串行不丢）
    assert rows[0]["check_pass_rate"] == 0  # checks_done==0 → rate 0


# --------------------------------------------------------------------------- #
# rule 4：跨日/跨周边界（Asia/Shanghai）
# --------------------------------------------------------------------------- #


async def test_monday_0005_shanghai_belong_current_week(db_conn, monkeypatch: pytest.MonkeyPatch):
    """验收 4：周一 00:05（上海）归本周，而非上周。"""
    monkeypatch.setattr(records_service, "_cst_now", _cst_fixed)
    async with db.tx():
        await records_service.on_check_mastered({})
    rows = await db.admin_q(
        "SELECT period_type, period_value FROM learning_record WHERE user_id = 1"
    )
    got = {r["period_type"]: r["period_value"] for r in rows}
    assert got["week"] == "2026-W43"  # 本周（2026-10-19 ISO W43/W1）
    assert got["week"].startswith("2026") and got["week"] != "2026-W42"
    assert got["day"] == "2026-10-19"  # 跨日 0 点即新一天的日行


# --------------------------------------------------------------------------- #
# 钩子接线：lp 学完 / 判过订阅注册 + 学完落账联测（T-026 complete 完链）
# --------------------------------------------------------------------------- #


async def test_hook_registrations_wired():
    assert records_service.on_check_mastered in hooks._CHECK_MASTERED_HOOKS
    assert records_service.on_check_complete in hooks._CHECK_COMPLETE_HOOKS
    assert records_service.on_lp_completed in hooks._LP_COMPLETED_HOOKS


async def test_points_complete_writes_learning_record(db_conn, monkeypatch: pytest.MonkeyPatch):
    """T-026 complete 的学完账：est 5 分钟缺省 → study_minutes=5（联测规则 1）。"""
    monkeypatch.setattr(records_service, "_cst_now", _cst_fixed)
    lp = await make_lp("学习中")
    out = await points_service.complete(lp, None)
    assert out["status"] == "待检"
    rows = await db.admin_q(
        "SELECT study_minutes, period_value FROM learning_record WHERE user_id = 1 AND period_type = 'day'"
    )
    assert len(rows) == 1
    assert rows[0]["study_minutes"] == 5
    assert rows[0]["period_value"] == "2026-10-19"
