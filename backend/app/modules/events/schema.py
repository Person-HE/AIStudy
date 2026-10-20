"""events schema（T-081，契约 §9 反序列化管网）：422 #1 由 pydantic 承担。

契约体：POST /events/batch {events:[{event_type, page_path:str(1..200), ts, meta?:json}], batch_id:str}
- B19：无 device_fp（无契约依据，不收）。
- event_type 的枚举合法性走服务端校验（#35 EVENT_TYPE_INVALID），不进 Literal——
  非法类型需要报 400 业务码而非 422（checker 在 service 层逐条检出）。
"""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class EventIn(BaseModel):
    event_type: str
    page_path: str = Field(min_length=1, max_length=200)
    ts: str
    meta: Optional[dict[str, Any]] = None


class BatchIn(BaseModel):
    events: list[EventIn]
    batch_id: str = Field(min_length=1)


class BatchOut(BaseModel):
    """202 响应：accepted + 逐条丢弃明细（契约 §9）。"""

    accepted: int
    dropped: list[dict[str, Any]]
