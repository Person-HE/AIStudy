"""plans 域 schema（T-025；契约 §3 today/plans/checklist 三端点体形）。"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

LpStatus = Literal["未学", "学习中", "待检", "检中", "已掌握", "需复习"]


class PointBrief(BaseModel):
    lp_id: int
    title: str
    est_minutes: int = Field(ge=3, le=10)
    status: LpStatus
    kb_id: int


class TodayItem(BaseModel):
    checklist_item_id: int
    done: bool
    points: list[PointBrief]


class GoalDecompose(BaseModel):
    goal_id: int
    decompose: dict  # {status, error_code?}


class TodayOut(BaseModel):
    date: str
    items: list[TodayItem]
    goals: list[GoalDecompose]  # 用户裁定 2026-10-19：契约 §3 注「未 ready 目标→空列表+decompose.status」的载体


class PlanBrief(BaseModel):
    plan_id: int
    path_id: int
    week_start: str
    checklist_count: int


class PlansOut(BaseModel):
    items: list[PlanBrief]


class PatchChecklistIn(BaseModel):
    done: bool


class ChecklistOut(BaseModel):
    checklist_item_id: int
    done: bool


__all__ = [
    "ChecklistOut",
    "GoalDecompose",
    "PatchChecklistIn",
    "PlanBrief",
    "PlansOut",
    "PointBrief",
    "TodayItem",
    "TodayOut",
]
