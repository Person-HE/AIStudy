from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class LearningStatusSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    role: str
    currentLevel: str
    primaryGoal: str


class ScheduleSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    availableDays: list[str]
    dailyHours: int
    preferredTime: str


class PreferencesSchema(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    learningStyle: str
    difficultyPreference: str


class UserProfileCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str
    email: str | None = None
    avatar: str | None = None
    learningStatus: LearningStatusSchema
    painPoints: list[str]
    schedule: ScheduleSchema
    preferences: PreferencesSchema


class UserProfileUpdate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str | None = None
    email: str | None = None
    avatar: str | None = None
    learningStatus: LearningStatusSchema | None = None
    painPoints: list[str] | None = None
    schedule: ScheduleSchema | None = None
    preferences: PreferencesSchema | None = None


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    name: str
    email: str | None
    avatar: str | None
    learningStatus: LearningStatusSchema
    painPoints: list[str]
    schedule: ScheduleSchema
    preferences: PreferencesSchema


class UserRegister(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    username: str
    email: str | None = None
    password: str


class UserLogin(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    username: str
    password: str


class TokenResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    refresh_token: str
