"""points 契约模型（T-026 complete / T-041 lesson / T-042 lesson/media；interaction-spec §5）。"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class CompleteIn(BaseModel):
    """契约 §5 体形 {study_seconds:int}；任务规则 3「缺省=est_minutes×60」→ Optional。

    偏差登记：契约写必填 int，任务件给缺省口径，取 Optional[int]（缺省按规则 3）。
    负值→422 #1（规则未给值，取全局参数校验口径）。
    """

    study_seconds: Optional[int] = Field(default=None, ge=0)


class CompleteOut(BaseModel):
    lp_id: int
    status: Literal["待检"]


class LessonMediaIn(BaseModel):
    """契约 §5 体形：键名 media_type（非 type——B17.8），含 text 分支。"""

    media_type: Literal["video", "animation", "text"]


class LessonMediaOut(BaseModel):
    """202 响应：text 时 media_id 省略；video/animation 必带（含行 reset 重渲亩）。"""

    media_id: Optional[int] = None
    job_id: int
