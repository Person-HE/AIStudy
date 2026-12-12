"""learner service（S1 门面）：GET /learner/state|timeline|profile 三端点编排。

- 只读域面：S1 不做任何干预（无 AI 调用、不触学习态原表、零写现有表）。
- 唯二落库（S0 修订 1 rule 7 v2 授权面 + 一.16 显式文档化副作用，均见子模块 docstring）：
    state.compute_state → state_snapshot 跃迁追加（无跃迁零写）
    profile.get_profile → learner_profile 天级/触发式 upsert（24h 内零写）
- timeline / profile 数据源全部经 events/records service 读口（一.14 禁跨模块直查表）。
"""
from __future__ import annotations

from typing import Any

from app.modules.learner import profile, state, timeline


async def get_state() -> dict[str, Any]:
    return await state.compute_state()


async def latest_state() -> dict[str, Any] | None:
    """最新会话态快照（含认知向量列）——agent 循环的学习者模型读口（S2，只读零写）。"""
    return await state.latest_snapshot()


async def get_timeline(minutes: int) -> dict[str, Any]:
    return await timeline.get_timeline(minutes)


async def get_profile() -> dict[str, Any]:
    return await profile.get_profile()
