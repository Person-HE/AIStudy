"""users 模块 pydantic 契约（interaction-spec §1 字段级）。"""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.modules.users.service import NICKNAME_MAX


class MeOut(BaseModel):
    user_id: int
    nickname: str
    level: int
    created_at: str


class PatchMeIn(BaseModel):
    nickname: str = Field(min_length=1, max_length=NICKNAME_MAX)


class SettingItem(BaseModel):
    key: str
    value: str


class SettingsOut(BaseModel):
    items: list[SettingItem]


class PutSettingIn(BaseModel):
    value: str


class SettingOut(BaseModel):
    key: str
    value: str
