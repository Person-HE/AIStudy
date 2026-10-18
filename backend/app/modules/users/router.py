"""users 路由（契约 §1 四端点；前缀由 api_router 统一挂 /api/v1）。"""
from __future__ import annotations

from fastapi import APIRouter

from app.modules.users import service
from app.modules.users.schema import (
    MeOut,
    PatchMeIn,
    PutSettingIn,
    SettingOut,
    SettingsOut,
)

router = APIRouter(tags=["users"])


@router.get("/me", response_model=MeOut)
async def get_me() -> MeOut:
    return MeOut(**(await service.get_me()))


@router.patch("/me", response_model=MeOut)
async def patch_me(body: PatchMeIn) -> MeOut:
    return MeOut(**(await service.patch_nickname(body.nickname)))


@router.get("/settings", response_model=SettingsOut)
async def get_settings() -> SettingsOut:
    return SettingsOut(items=await service.list_settings())


@router.put("/settings/{key}", response_model=SettingOut)
async def put_setting(key: str, body: PutSettingIn) -> SettingOut:
    got = await service.put_setting(key, body.value)
    return SettingOut(**got)
