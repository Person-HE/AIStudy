"""记录聚合域 service（T-061）：learning_record 四周期 upsert + GET /records。

- 周期口径：UTC 存、Asia/Shanghai 计算周期值（B16）——upsert 时由 `_cst_now()`
  取上海本地时间生成 day/week/month/year 四行（跨日 0 点/周一 00:05 归本周期）。
- 指标（domain-model §2）：points_mastered/checks_done/check_pass_rate/study_minutes
  /status_snapshot（规则聚合 JSON，非 AI、不落 ai_call_log——flows §7）。
- 向上钩子（core/hooks 订阅、调用方事务内参与落账，bump 不再开 tx）：
  on_check_complete → checks_done+1；on_check_mastered → points_mastered+1；
  on_lp_completed → study_minutes+minutes。
- check_pass_rate：每次 merge 后按 mastering 占比重算 = 若（checks_done 合计）>0
  则（points_mastered 合计）/（checks_done 合计），否则 0（规则 2）。
- 无数据返回全 0 结构（AC-015-2 不报错）；period/value 非法 → 400 #31。
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Final, Mapping

from zoneinfo import ZoneInfo

from app.core import db, hooks
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

_CST: Final[ZoneInfo] = ZoneInfo("Asia/Shanghai")

_PERIOD_TYPES: Final[tuple[str, ...]] = ("day", "week", "month", "year")

# value 形态（domain-model §2 / 契约 §7）：day 'YYYY-MM-DD'；week 'YYYY-Www'（ISO）；
# month 'YYYY-MM'；year 'YYYY'——非法一律 #31（B27④ 唯一 400 码）。
_PERIOD_VALUE_RES: Final[Mapping[str, re.Pattern[str]]] = {
    "day": re.compile(r"^\d{4}-\d{2}-\d{2}$"),
    "week": re.compile(r"^\d{4}-W(?:0[1-9]|[1-4]\d|5[0-3])$"),
    "month": re.compile(r"^\d{4}-(?:0[1-9]|1[0-2])$"),
    "year": re.compile(r"^\d{4}$"),
}

_ZEROS: Final[dict[str, Any]] = {
    "points_mastered": 0,
    "checks_done": 0,
    "check_pass_rate": 0,
    "study_minutes": 0,
    "status_snapshot": {},
    "updated_at": None,
}


def _cst_now() -> datetime:
    """上海本地时间（跨日/跨周单测经 monkeypatch 本函数固定）。"""
    return datetime.now(tz=_CST)


def _period_value(period_type: str, dt: datetime) -> str:
    if period_type == "day":
        return dt.date().isoformat()
    if period_type == "week":
        iso = dt.date().isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    if period_type == "month":
        return f"{dt.year}-{dt.month:02d}"
    return str(dt.year)


def _validate_period(period: str, value: str) -> None:
    rx = _PERIOD_VALUE_RES.get(period)
    if rx is None:
        raise AppError(
            ErrorCode.RECORD_PERIOD_INVALID, details={"period": period, "value": value}
        )
    if not rx.match(value):
        raise AppError(
            ErrorCode.RECORD_PERIOD_INVALID, details={"period": period, "value": value}
        )


# 单周期 upsert（规则 2：tx 内 ON CONFLICT DO UPDATE——部分唯一索引已建；
# merge 列全部由 SQL 端展开，rate/快照按合计重算，见下方表达式）。
_UPSERT = (
    "INSERT INTO learning_record (user_id, period_type, period_value, points_mastered, "
    "checks_done, check_pass_rate, study_minutes, status_snapshot, created_at, updated_at) "
    "VALUES (:user_id, :pt, :pv, :pm, :cd, :rate, :sm, :snap, :now, :now) "
    "ON CONFLICT(user_id, period_type, period_value) WHERE deleted_at IS NULL DO UPDATE SET "
    "points_mastered = learning_record.points_mastered + excluded.points_mastered, "
    "checks_done = learning_record.checks_done + excluded.checks_done, "
    "study_minutes = learning_record.study_minutes + excluded.study_minutes, "
    "check_pass_rate = CASE WHEN learning_record.checks_done + excluded.checks_done > 0 "
    "THEN CAST(learning_record.points_mastered + excluded.points_mastered AS REAL) "
    "/ (learning_record.checks_done + excluded.checks_done) ELSE 0 END, "
    "status_snapshot = json_object("
    "'points_mastered', learning_record.points_mastered + excluded.points_mastered, "
    "'checks_done', learning_record.checks_done + excluded.checks_done, "
    "'study_minutes', learning_record.study_minutes + excluded.study_minutes), "
    "updated_at = :now"
)


async def _bump_all(*, pm_delta: int, cd_delta: int, sm_delta: int) -> None:
    """对 day/week/month/year 四行同事务 upsert（规则 1/2；复用调用方 tx）。"""
    now_cst = _cst_now()
    now = datetime.now(tz=_CST).strftime("%Y-%m-%dT%H:%M:%SZ")
    rate_new = (pm_delta / cd_delta) if cd_delta > 0 else 0.0
    snap_new = json.dumps(
        {
            "points_mastered": pm_delta,
            "checks_done": cd_delta,
            "study_minutes": sm_delta,
        },
        ensure_ascii=False,
    )
    params = {
        "pm": pm_delta,
        "cd": cd_delta,
        "rate": rate_new,
        "sm": sm_delta,
        "snap": snap_new,
        "now": now,
    }
    for pt in _PERIOD_TYPES:
        pv = _period_value(pt, now_cst)
        await db.execute(_UPSERT, {**params, "pt": pt, "pv": pv})


async def on_check_complete(payload: dict[str, Any]) -> None:
    """检完成账（任何判定结果：checks_done+1）。"""
    await _bump_all(pm_delta=0, cd_delta=1, sm_delta=0)


async def on_check_mastered(payload: dict[str, Any]) -> None:
    """判过账（points_mastered+1；订阅同检 complete 后执行，rate 随之重算）。"""
    await _bump_all(pm_delta=1, cd_delta=0, sm_delta=0)


async def on_lp_completed(payload: dict[str, Any]) -> None:
    """学完账（study_minutes+minutes，T-026 complete 缺省口径已折算分钟）。"""
    minutes = int(payload["minutes"])
    await _bump_all(pm_delta=0, cd_delta=0, sm_delta=minutes)


# 模块导入期注册（hooks registry 幂等：每进程仅一次）。
hooks.register_check_complete(on_check_complete)
hooks.register_check_mastered(on_check_mastered)
hooks.register_lp_completed(on_lp_completed)


def _parse_snapshot(raw: Any) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


async def get_record(period: str, value: str) -> dict[str, Any]:
    """GET /records 单期聚合（契约 §7；空态规则 3/AC-015-2）。"""
    _validate_period(period, value)
    row = await db.q_one(
        "SELECT points_mastered, checks_done, check_pass_rate, study_minutes, "
        "status_snapshot, updated_at FROM learning_record "
        "WHERE user_id = :user_id AND period_type = :pt AND period_value = :pv "
        "AND deleted_at IS NULL",
        {"pt": period, "pv": value},
    )
    if row is None:
        merged = {**_ZEROS, "period_type": period, "period_value": value}
        merged["status_snapshot"] = dict(_ZEROS["status_snapshot"])
        return merged
    snapshot = _parse_snapshot(row["status_snapshot"])
    return {
        "period_type": period,
        "period_value": value,
        "points_mastered": int(row["points_mastered"]),
        "checks_done": int(row["checks_done"]),
        "check_pass_rate": float(row["check_pass_rate"]),
        "study_minutes": int(row["study_minutes"]),
        "status_snapshot": snapshot,
        "updated_at": row["updated_at"],
    }
