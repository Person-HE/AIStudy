"""push 订阅 schema（T-093 rule 1：契约 §10 体形，缺字段必填 → 422 #1）。

体形固定 {endpoint, keys:{p256dh, auth}}（订阅端点取自推送服务的
PushSubscriptionJSON 键集；无附加字段——契约外字段加戏禁）。
"""
from __future__ import annotations

from pydantic import BaseModel


class PushKeysIn(BaseModel):
    p256dh: str
    auth: str


class PushSubscriptionIn(BaseModel):
    endpoint: str
    keys: PushKeysIn
