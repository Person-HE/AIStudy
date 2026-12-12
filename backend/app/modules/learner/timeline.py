"""learner timeline（S1）：GET /learner/timeline 窗口行为分桶聚合（纯规则，无 LLM）。

- 数据源唯一：events.service.read_recent_events（一.14 禁直查 behavior_event）。
- 5 分钟桶（300s，S1 固定粒度）；窗口 minutes ∈ [5,1440]（router Query 先行约束，
  此处防御性收口）；桶升序；未来 ts（events 准入窗 now±1h 内）收口进最新桶。
- 只读：本函数零写。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.modules.events import service as events_service
from app.modules.learner.schema import TimelineBucket

_BUCKET_S = 300
_WINDOW_MIN = 5
_WINDOW_MAX = 24 * 60

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _clamp_window(minutes: int) -> int:
    return max(_WINDOW_MIN, min(int(minutes), _WINDOW_MAX))


async def get_timeline(minutes: int) -> dict[str, Any]:
    """窗口行为分桶：读口单查询 → 5 分钟桶计数（桶升序，含空桶补 0）。"""
    window = _clamp_window(minutes)
    events = await events_service.read_recent_events(window)
    now = datetime.now(timezone.utc)
    n_buckets = -(-window * 60 // _BUCKET_S)  # ceil
    counts: list[dict[str, int]] = [{} for _ in range(n_buckets)]
    for ev in events:
        try:
            ts = datetime.fromisoformat(ev["ts"].replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        age_s = (now - ts).total_seconds()
        idx = int(age_s // _BUCKET_S)
        if idx < 0:  # 未来 ts（±1h 准入窗内）收口最新桶
            idx = 0
        elif idx >= n_buckets:  # 防御：读口窗口与分桶边界竞态
            idx = n_buckets - 1
        etype = ev["event_type"]
        counts[idx][etype] = counts[idx].get(etype, 0) + 1

    buckets: list[TimelineBucket] = []
    total = 0
    for i in range(n_buckets - 1, -1, -1):  # 旧→新
        start = now - timedelta(seconds=(i + 1) * _BUCKET_S)
        bucket_counts = counts[i]
        total += sum(bucket_counts.values())
        buckets.append(
            TimelineBucket(bucket_start=start.strftime(_ISO), counts=bucket_counts).model_dump()
        )
    return {
        "minutes": window,
        "bucket_seconds": _BUCKET_S,
        "buckets": buckets,
        "event_total": total,
    }
