"""admin 本机运维 service（T-105，契约 §12 仅 127.0.0.1 回环部署）。

- GET /admin/ai-stats：ai_call_log 全局 SQL 聚合（ops §4——v1 本机无鉴权，
  不走租户闸 R6，读经 db.ops_q 运维口；响应零 prompt/key/model 字段）。
- days:int(1..30) 默认 7（契约）；非法 → 422 #1 details.field=days（统一口径）。
- p95=升序样本偏移 ceil(0.95n)-1（无库内百分位；calls=0 → p95=0、rate=0.0）。
- by_purpose 仅含有调用的 purpose（calls 倒序）；top_error_codes=非空 error_code
  计数倒序 LIMIT 5。
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Final

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

_DAYS_MIN: Final[int] = 1
_DAYS_MAX: Final[int] = 30
_DAYS_DEFAULT: Final[int] = 7


def parse_days(raw: str | None) -> int:
    """契约 days:int(1..30) 默认 7；缺省/非 int/越界 → 422 #1 field=days。"""
    if raw is None:
        return _DAYS_DEFAULT
    try:
        days = int(raw)
    except ValueError:
        raise AppError(ErrorCode.VALIDATION_ERROR, details={"field": "days"}) from None
    if not (_DAYS_MIN <= days <= _DAYS_MAX):
        raise AppError(ErrorCode.VALIDATION_ERROR, details={"field": "days"})
    return days


def _p95(samples: list[int]) -> int:
    if not samples:
        return 0
    ordered = sorted(samples)
    idx = max(0, math.ceil(len(ordered) * 0.95) - 1)
    return int(ordered[idx])


async def ai_stats(days: int) -> dict[str, Any]:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    cut_params = {"c": cutoff}

    head = await db.ops_q_one(
        "SELECT COUNT(*) AS calls, COALESCE(SUM(ok), 0) AS ok_calls, "
        "COALESCE(SUM(COALESCE(tokens_in, 0) + COALESCE(tokens_out, 0)), 0) AS tokens "
        "FROM ai_call_log WHERE created_at >= :c",
        cut_params,
    )
    calls = int(head["calls"])
    ok_calls = int(head["ok_calls"])
    lat_rows = await db.ops_q(
        "SELECT latency_ms FROM ai_call_log WHERE created_at >= :c AND latency_ms IS NOT NULL",
        cut_params,
    )
    p95 = _p95([int(r["latency_ms"]) for r in lat_rows])

    purpose_rows = await db.ops_q(
        "SELECT purpose, COUNT(*) AS calls, COALESCE(SUM(ok), 0) AS ok_calls "
        "FROM ai_call_log WHERE created_at >= :c GROUP BY purpose ORDER BY calls DESC, purpose ASC",
        cut_params,
    )
    by_purpose: list[dict[str, Any]] = [
        {
            "purpose": r["purpose"],
            "calls": int(r["calls"]),
            "success_rate": (int(r["ok_calls"]) / int(r["calls"])) if int(r["calls"]) else 0.0,
            "p95_latency_ms": _p95(
                [
                    int(x["latency_ms"])
                    for x in await db.ops_q(
                        "SELECT latency_ms FROM ai_call_log "
                        "WHERE created_at >= :c AND purpose = :p AND latency_ms IS NOT NULL",
                        {"c": cutoff, "p": r["purpose"]},
                    )
                ]
            ),
        }
        for r in purpose_rows
    ]

    err_rows = await db.ops_q(
        "SELECT error_code AS code, COUNT(*) AS count FROM ai_call_log "
        "WHERE created_at >= :c AND error_code IS NOT NULL "
        "GROUP BY error_code ORDER BY count DESC, code ASC LIMIT 5",
        cut_params,
    )

    return {
        "window_days": days,
        "calls": calls,
        "success_rate": (ok_calls / calls) if calls else 0.0,
        "p95_latency_ms": p95,
        "tokens_total": int(head["tokens"]),
        "by_purpose": by_purpose,
        "top_error_codes": [{"code": r["code"], "count": int(r["count"])} for r in err_rows],
    }
