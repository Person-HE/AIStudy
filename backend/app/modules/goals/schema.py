"""goals 域 schema（T-024；契约 §3 四端点体形逐字）。

B4/B17.2 口径：POST /goals 仅三字段（无 title/target_minutes）；refine 仅 target_depth
（无 refine_kp_id）；无 DELETE 端点（B19 同类，goal 删除/归档不在 v1 契约）。
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class GoalCreateIn(BaseModel):
    description: str = Field(min_length=1, max_length=500)
    source_text: str = ""
    diagnostic_id: Optional[int] = None


class RefineIn(BaseModel):
    target_depth: Literal["learning_point"]


class GoalCreateOut(BaseModel):
    goal_id: int
    job_id: int
    kb_id: int


class DecomposeState(BaseModel):
    """decompose.status 由 job_task 推导（T-023 规则 3）：done→ready。"""

    status: Literal["pending", "running", "ready", "failed"]
    error_code: Optional[str] = None


class GoalItem(BaseModel):
    goal_id: int
    description: str
    status: str
    kb_id: Optional[int] = None
    decompose: DecomposeState


class GoalsOut(BaseModel):
    items: list[GoalItem]


class PathBrief(BaseModel):
    path_id: int
    kp_order: list[int]


class PlanBrief(BaseModel):
    plan_id: int
    week_start: str


class GoalDetail(BaseModel):
    goal_id: int
    description: str
    status: str
    kb_id: Optional[int] = None
    decompose: DecomposeState
    path: Optional[PathBrief] = None
    plans: Optional[list[PlanBrief]] = None


class RefineOut(BaseModel):
    job_id: int


__all__ = [
    "DecomposeState",
    "GoalCreateIn",
    "GoalCreateOut",
    "GoalDetail",
    "GoalItem",
    "GoalsOut",
    "PathBrief",
    "PlanBrief",
    "RefineIn",
    "RefineOut",
]
