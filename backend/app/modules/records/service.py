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
from datetime import date, datetime, timedelta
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


# 单周期 upsert（规则 2：tx 内 INSERT...ON CONFLICT DO UPDATE——部分唯一索引已建；
# merge 值先在 python 端读改算（BEGIN IMMEDIATE 串行保证），随后整列覆盖，
# 快照保留 recent_mastered 列表（T-063 最近学会列表数据源）。
_UPSERT = (
    "INSERT INTO learning_record (user_id, period_type, period_value, points_mastered, "
    "checks_done, check_pass_rate, study_minutes, status_snapshot, created_at, updated_at) "
    "VALUES (:user_id, :pt, :pv, :pm, :cd, :rate, :sm, :snap, :now, :now) "
    "ON CONFLICT(user_id, period_type, period_value) WHERE deleted_at IS NULL DO UPDATE SET "
    "points_mastered = excluded.points_mastered, "
    "checks_done = excluded.checks_done, "
    "study_minutes = excluded.study_minutes, "
    "check_pass_rate = excluded.check_pass_rate, "
    "status_snapshot = excluded.status_snapshot, "
    "updated_at = :now"
)

_RECENT_LIST_MAX = 10


def _merged_snapshot(
    base: dict[str, Any], *, pm: int, cd: int, sm: int, entry: dict[str, Any] | None
) -> dict[str, Any]:
    """规则聚合快照（flows §7）：三指标合计 + recent_mastered 列表（新前旧后 cap10）。"""
    old_list = [x for x in (base.get("recent_mastered") or []) if isinstance(x, dict)]
    lst = ([entry] if entry else []) + old_list
    return {
        "points_mastered": pm,
        "checks_done": cd,
        "study_minutes": sm,
        "recent_mastered": lst[:_RECENT_LIST_MAX],
    }


async def _bump_all(
    *, pm_delta: int, cd_delta: int, sm_delta: int, entry: dict[str, Any] | None = None
) -> None:
    """对 day/week/month/year 四行同事务 upsert（规则 1/2；复用调用方 tx）。"""
    now_cst = _cst_now()
    now = datetime.now(tz=_CST).strftime("%Y-%m-%dT%H:%M:%SZ")
    for pt in _PERIOD_TYPES:
        pv = _period_value(pt, now_cst)
        row = await db.q_one(
            "SELECT points_mastered, checks_done, study_minutes, status_snapshot "
            "FROM learning_record WHERE user_id = :user_id AND period_type = :pt "
            "AND period_value = :pv AND deleted_at IS NULL",
            {"pt": pt, "pv": pv},
        )
        pm = (int(row["points_mastered"]) if row else 0) + pm_delta
        cd = (int(row["checks_done"]) if row else 0) + cd_delta
        sm = (int(row["study_minutes"]) if row else 0) + sm_delta
        base = _parse_snapshot(row["status_snapshot"]) if row else {}
        snapshot = _merged_snapshot(base, pm=pm, cd=cd, sm=sm, entry=entry)
        await db.execute(
            _UPSERT,
            {
                "pt": pt,
                "pv": pv,
                "pm": pm,
                "cd": cd,
                "rate": round(pm / cd, 4) if cd > 0 else 0.0,
                "sm": sm,
                "snap": json.dumps(snapshot, ensure_ascii=False),
                "now": now,
            },
        )


async def on_check_complete(payload: dict[str, Any]) -> None:
    """检完成账（任何判定结果：checks_done+1）。"""
    await _bump_all(pm_delta=0, cd_delta=1, sm_delta=0)


async def on_check_mastered(payload: dict[str, Any]) -> None:
    """判过账：points_mastered+1 + 快照 recent_mastered 插队（recent 列表）。"""
    entry = {"lp_id": int(payload.get("lp_id") or 0), "title": str(payload.get("lp_title") or "")}
    await _bump_all(pm_delta=1, cd_delta=0, sm_delta=0, entry=entry)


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


# --------------------------------------------------------------------------- #
# range 趋势查询（T-065，契约 §7）：GET /records/range?period&from&to
# - from/to 格式随 period（同 #31 正则），非法或 from>to → 422 #1（VALIDATION_ERROR）
# - 带 period_type=week 的不存在 ISO 周（如 2027-W53）→ 422 #1（格式非法）
# - 跨度（含端点期数）>92 → 422 #1（RANGE_TOO_LARGE 复用 B13#18 收编为 details.range_too_large）
# - 缺期补 0 行（含端点）；total=跨度内合计（rate 重算），响应恒含 items/total 两键
# --------------------------------------------------------------------------- #

_RANGE_MAX_SPAN: Final[int] = 92


def _invalid_range(field: str, **details: Any) -> AppError:
    return AppError(
        ErrorCode.VALIDATION_ERROR, details={"field": field, "part": "range", **details}
    )


def _parse_range_label(period: str, value: str) -> tuple[int, ...] | None:
    """from/to 标签解析；正则外形态或不存在 ISO 周 → None（422 #1）。"""
    if not _PERIOD_VALUE_RES[period].match(value):
        return None
    if period == "day":
        return tuple(map(int, value.split("-")))
    if period == "week":
        y, w = value.split("-W")
        year, week = int(y), int(w)
        try:
            date.fromisocalendar(year, week, 1)  # 不存在的 ISO 周 → ValueError
        except ValueError:
            return None
        return (year, week)
    if period == "month":
        y, m = value.split("-")
        return (int(y), int(m))
    return (int(value),)


def _enumerate_range(period: str, from_value: str, to_value: str) -> list[str]:
    """含端点期值序列（升序）；from>to / 跨度>92 / 非法标签 → 422 #1。"""
    mf = _parse_range_label(period, from_value)
    mt = _parse_range_label(period, to_value)
    if mf is None or mt is None:
        raise _invalid_range("from" if mf is None else "to")
    if mf > mt:
        raise _invalid_range("range", reason="from_greater_than_to")
    if period == "day":
        d0 = date(mf[0], mf[1], mf[2])
        d1 = date(mt[0], mt[1], mt[2])
        span = (d1 - d0).days + 1
        if span > _RANGE_MAX_SPAN:
            raise _invalid_range("range", span=span, max_span=_RANGE_MAX_SPAN)
        return [
            (d0 + timedelta(days=i)).isoformat() for i in range(span)
        ]
    if period == "week":
        w0 = date.fromisocalendar(mf[0], mf[1], 1)
        w1 = date.fromisocalendar(mt[0], mt[1], 1)
        span = (w1 - w0).days // 7 + 1
        if span > _RANGE_MAX_SPAN:
            raise _invalid_range("range", span=span, max_span=_RANGE_MAX_SPAN)
        out = []
        for i in range(span):
            iso = (w0 + timedelta(days=7 * i)).isocalendar()
            out.append(f"{iso.year}-W{iso.week:02d}")
        return out
    if period == "month":
        idx0, idx1 = mf[0] * 12 + mf[1], mt[0] * 12 + mt[1]
        span = idx1 - idx0 + 1
        if span > _RANGE_MAX_SPAN:
            raise _invalid_range("range", span=span, max_span=_RANGE_MAX_SPAN)
        return [f"{(idx0 + i) // 12}-{(idx0 + i) % 12:02d}" for i in range(span)]
    span = mt[0] - mf[0] + 1
    if span > _RANGE_MAX_SPAN:
        raise _invalid_range("range", span=span, max_span=_RANGE_MAX_SPAN)
    return [str(y) for y in range(mf[0], mt[0] + 1)]


async def get_range(period: str, from_value: str, to_value: str) -> dict[str, Any]:
    """GET /records/range（契约 §7）：{items:[单期结构…], total:{…}}；缺期补 0 行。"""
    labels = _enumerate_range(period, from_value, to_value)
    placeholders = ", ".join(f":v{i}" for i in range(len(labels)))
    params: dict[str, Any] = {"pt": period, **{f"v{i}": v for i, v in enumerate(labels)}}
    rows = await db.q(
        f"SELECT period_value, points_mastered, checks_done, check_pass_rate, "
        f"study_minutes, status_snapshot, updated_at FROM learning_record "
        f"WHERE user_id = :user_id AND period_type = :pt AND period_value IN ({placeholders}) "
        f"AND deleted_at IS NULL",
        params,
    )
    by_value = {r["period_value"]: r for r in rows}
    items: list[dict[str, Any]] = []
    pm_total = cd_total = sm_total = 0
    for label in labels:
        row = by_value.get(label)
        snapshot = _parse_snapshot(row["status_snapshot"]) if row else {}
        pm = int(row["points_mastered"]) if row else 0
        cd = int(row["checks_done"]) if row else 0
        sm = int(row["study_minutes"]) if row else 0
        pm_total += pm
        cd_total += cd
        sm_total += sm
        items.append(
            {
                "period_type": period,
                "period_value": label,
                "points_mastered": pm,
                "checks_done": cd,
                "check_pass_rate": float(row["check_pass_rate"]) if row else 0.0,
                "study_minutes": sm,
                "status_snapshot": snapshot,
                "updated_at": row["updated_at"] if row else None,
            }
        )
    total = {
        "period_type": period,
        "period_value": f"{from_value}~{to_value}",
        "points_mastered": pm_total,
        "checks_done": cd_total,
        "check_pass_rate": round(pm_total / cd_total, 4) if cd_total > 0 else 0.0,
        "study_minutes": sm_total,
        "status_snapshot": {},
        "updated_at": None,
    }
    return {"items": items, "total": total}
