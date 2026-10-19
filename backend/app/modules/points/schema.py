"""points 契约模型（T-026；interaction-spec §5 points/complete 行）。"""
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
