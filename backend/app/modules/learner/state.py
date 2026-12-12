"""learner state（S1）：GET /learner/state 认知向量 + 会话态（纯规则 EWMA，无 LLM）。

- 数据源唯一：events.service.read_recent_events（一.14）；快照读写仅限适配域
  state_snapshot 表（S0 修订 1 rule 7 v2 授权面；禁触学习态原表）。
- 认知向量（∈[0,1]，5 分钟桶 EWMA，桶序=新→旧）：
    engagement = EWMA_α=0.4(min(1, 桶活跃度/10))；活跃度=click+dwell+0.5·scroll+0.25·page_view
    focus      = 1 − EWMA_α=0.5(min(1, 桶 focus_loss 数))
    frustration= EWMA_α=0.5(min(1, 0.5·桶 intervention 数 + 0.3·max(0, 桶 loss 数−1)))
    fatigue    = min(1, 0.7·EWMA_α=0.3(桶在场且低活跃) + min(0.3, 窗口跨度分钟/240))
- 会话态映射（优先级降序）：frustration≥0.6→frustrated；fatigue≥0.6→fatigued；
  focus≤0.4 且 engagement≥0.3→distracted；focus≥0.7 且 engagement≥0.7→flow；否则 normal。
- 落库口径（显式副作用，一.16 文档化）：**跃迁才追加** state_snapshot——首次
  （无任何快照）或 session_state 与最近快照不同才写一行（只追加，幂等：无跃迁零写）。
  其余情况零写，响应恒回当前向量。
- 本文件零 LLM、零 AI 调用（S1 纯规则计算口径）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core import db
from app.modules.events import service as events_service
from app.modules.learner.schema import CognitiveVector, SessionState

_BUCKET_S = 300
_WINDOW_MIN = 60
_ISO = "%Y-%m-%dT%H:%M:%SZ"

_EVENT_UNITS: dict[str, float] = {
    "click": 1.0,
    "dwell": 1.0,
    "scroll": 0.5,
    "page_view": 0.25,
}
_UNITS_CAP = 10.0
_PRESENCE_MIN_UNITS = 1.0  # 桶在场判定阈值（低于=低活跃在场）

# 会话态阈值（会话态=聚合判定值，非监测灵敏度运行参数——S1 定值常量，非调节面）
_T_FRUSTRATED = 0.6
_T_FATIGUED = 0.6
_T_FOCUS_LOW = 0.4
_T_ENGAGE_MIN = 0.3
_T_FOCUS_HIGH = 0.7
_T_ENGAGE_HIGH = 0.7


def _ewma(series: list[float], alpha: float) -> float:
    """指数滑动平均（series 新→旧；首项直入，其余逐桶衰减）。"""
    v = 0.0
    for x in series:
        v = alpha * x + (1 - alpha) * v
    return v


def _parse_ts(raw: str) -> datetime | None:
    try:
        ts = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return ts.replace(tzinfo=timezone.utc) if ts.tzinfo is None else ts


def _bucket_features(events: list[dict[str, Any]], now: datetime) -> list[dict[str, float]]:
    """窗口事件 → 每桶特征（units/losses/interventions/presence；桶 0=最新）。"""
    n = _WINDOW_MIN * 60 // _BUCKET_S
    feats = [
        {"units": 0.0, "losses": 0.0, "interventions": 0.0, "presence": 0.0} for _ in range(n)
    ]
    first_ts: datetime | None = None
    for ev in events:
        ts = _parse_ts(ev["ts"])
        if ts is None:
            continue
        age_s = (now - ts).total_seconds()
        idx = int(age_s // _BUCKET_S)
        if idx < 0:
            idx = 0
        elif idx >= n:
            idx = n - 1
        b = feats[idx]
        etype = ev["event_type"]
        if etype == "focus_loss":
            b["losses"] += 1
        elif etype == "intervention":
            b["interventions"] += 1
        elif etype in _EVENT_UNITS:
            b["units"] += _EVENT_UNITS[etype]
        if etype in _EVENT_UNITS or etype in ("idle_tick",):
            b["presence"] = 1.0
        if first_ts is None or ts < first_ts:
            first_ts = ts
    span_min = _WINDOW_MIN if first_ts is None else min(_WINDOW_MIN, (now - first_ts).total_seconds() / 60)
    for b in feats:
        b["span_factor"] = 0.0 if first_ts is None else min(0.3, span_min / 240)
    return feats


def _cognitive_vector(feats: list[dict[str, float]]) -> CognitiveVector:
    """桶特征 → 四维认知向量（新→旧 EWMA；clamp [0,1]，round 3）。"""
    newest_first = list(reversed(feats))
    units = [min(1.0, b["units"] / _UNITS_CAP) for b in newest_first]
    losses = [min(1.0, b["losses"]) for b in newest_first]
    fr = [min(1.0, 0.5 * b["interventions"] + 0.3 * max(0.0, b["losses"] - 1)) for b in newest_first]
    tired = [1.0 if b["presence"] > 0 and b["units"] < _PRESENCE_MIN_UNITS else 0.0 for b in newest_first]
    span = newest_first[0]["span_factor"]
    engagement = min(1.0, _ewma(units, 0.4))
    focus = max(0.0, 1.0 - _ewma(losses, 0.5))
    frustration = min(1.0, _ewma(fr, 0.5))
    fatigue = min(1.0, 0.7 * _ewma(tired, 0.3) + span)
    return CognitiveVector(
        focus=round(focus, 3),
        fatigue=round(fatigue, 3),
        engagement=round(engagement, 3),
        frustration=round(frustration, 3),
    )


def _session_state(v: CognitiveVector) -> SessionState:
    if v.frustration >= _T_FRUSTRATED:
        return "frustrated"
    if v.fatigue >= _T_FATIGUED:
        return "fatigued"
    if v.focus <= _T_FOCUS_LOW and v.engagement >= _T_ENGAGE_MIN:
        return "distracted"
    if v.focus >= _T_FOCUS_HIGH and v.engagement >= _T_ENGAGE_HIGH:
        return "flow"
    return "normal"


async def _latest_snapshot() -> dict[str, Any] | None:
    return await db.q_one(
        "SELECT session_state, focus, fatigue, engagement, frustration, created_at "
        "FROM state_snapshot WHERE user_id = :user_id AND deleted_at IS NULL "
        "ORDER BY id DESC LIMIT 1",
        {},
    )


async def latest_snapshot() -> dict[str, Any] | None:
    """最新会话态快照（含向量列）——agent 循环消费的学习者模型落库读口（S2）。"""
    return await _latest_snapshot()


def _basis(feats: list[dict[str, float]], events: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "window_minutes": _WINDOW_MIN,
        "events": len(events),
        "focus_losses": int(sum(b["losses"] for b in feats)),
        "interventions": int(sum(b["interventions"] for b in feats)),
    }


async def compute_state() -> dict[str, Any]:
    """GET /learner/state 全量：读口聚合 → 向量/会话态 → 跃迁才追加 state_snapshot。"""
    now = datetime.now(timezone.utc)
    events = await events_service.read_recent_events(_WINDOW_MIN)
    feats = _bucket_features(events, now)
    vector = _cognitive_vector(feats)
    state = _session_state(vector)
    latest = await _latest_snapshot()
    transition = latest is None or latest["session_state"] != state
    written = False
    if transition:  # 显式副作用（一.16 文档化）：只追加、无跃迁零写
        async with db.tx():
            await db.execute(
                "INSERT INTO state_snapshot (user_id, session_state, prev_state, focus, "
                "fatigue, engagement, frustration, basis, created_at) VALUES "
                "(:user_id, :st, :prev, :focus, :fatigue, :eng, :frus, :basis, :now)",
                {
                    "st": state,
                    "prev": latest["session_state"] if latest else None,
                    "focus": vector.focus,
                    "fatigue": vector.fatigue,
                    "eng": vector.engagement,
                    "frus": vector.frustration,
                    "basis": json.dumps(_basis(feats, events), ensure_ascii=False),
                    "now": now.strftime(_ISO),
                },
            )
        written = True
    return {
        "session_state": state,
        "prev_state": latest["session_state"] if latest else None,
        "vector": vector.model_dump(),
        "snapshot_written": written,
        "computed_at": now.strftime(_ISO),
    }
