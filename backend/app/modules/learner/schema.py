"""learner schema（S1 只读面）：GET /learner/* 三端点响应模型（字段级 pydantic，一.13）。

- 查询参数约束（timeline.minutes）走 Query(ge/le) → 422 #1 由 pydantic 管网承担。
- state.session_state 五值 Literal 与 0002 迁移 CHECK 同源（迁移文件唯一权威）。
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

SessionState = Literal["flow", "normal", "distracted", "fatigued", "frustrated"]


class CognitiveVector(BaseModel):
    """认知向量 ∈ [0,1]（rule 7 v2 聚合状态向量面——数值，无正文）。"""

    focus: float = Field(ge=0.0, le=1.0)
    fatigue: float = Field(ge=0.0, le=1.0)
    engagement: float = Field(ge=0.0, le=1.0)
    frustration: float = Field(ge=0.0, le=1.0)


class StateOut(BaseModel):
    """GET /learner/state：当前认知向量 + 会话态；snapshot_written=本次跃迁是否追加快照。"""

    session_state: SessionState
    prev_state: Optional[SessionState] = None
    vector: CognitiveVector
    snapshot_written: bool
    computed_at: str


class TimelineBucket(BaseModel):
    """5 分钟桶：按 event_type 计数（聚合数值面）。"""

    bucket_start: str
    counts: dict[str, int]


class TimelineOut(BaseModel):
    """GET /learner/timeline?minutes：窗口分桶计数（桶升序）。"""

    minutes: int = Field(ge=5, le=1440)
    bucket_seconds: int
    buckets: list[TimelineBucket]
    event_total: int


class ProfileOut(BaseModel):
    """GET /learner/profile：画像短标签 + 聚合指标 + 依据口径；refreshed=本次是否重算落库。"""

    tags: list[str]
    metrics: dict[str, Any]
    basis: dict[str, Any]
    updated_at: Optional[str] = None
    refreshed: bool
