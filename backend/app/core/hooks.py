"""core/hooks（T-054/T-061）：跨域钩子注册表。

订阅位：
- 检域 mastered（T-054 emit；判过事务内触发）：T-071 复习排期、T-061 记录/成就、
  T-025 checklist 级联。
- 检域 complete（T-061 接线；判定事务内逐检触发一次）：T-061 记录 checks_done。
- 学习完成（T-026 points.complete 事务内触发）：T-061 记录 study_minutes。
- 计划清单变更（T-025 patch 触发）：T-062 统计联动（T-061 不订阅）。
- 复习到期（T-072 dispatch 事务内逐任务触发）：T-091 站内通知（占位=无订阅）。

- emit 恰一次：由调用方事务内单次触发（rule 2c）＋ complete 幂等守卫（rule 4：已
  finished 的重放不进迁移分支）共同保证；单个订阅方的幂等由其自身任务契约负责。
- 订阅方注册需幂等（重复 complete 不重入 loop——T-054 验收「钩子只跑一次」）。
- 订阅体内禁止再开 db.tx()（registry 调用方已在事务内——constitution 一.15 同
  事务落账；bump 类订阅直接复用调用方连接，见 modules/records/service.py）。
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable

HookFn = Callable[[dict[str, Any]], Awaitable[None]]

_CHECK_MASTERED_HOOKS: list[HookFn] = []
_CHECK_COMPLETE_HOOKS: list[HookFn] = []
_LP_COMPLETED_HOOKS: list[HookFn] = []
_REVIEW_DUE_HOOKS: list[HookFn] = []


def register_check_mastered(fn: HookFn) -> HookFn:
    """注册判过钩子（模块导入期注册；测试可用 _CHECK_MASTERED_HOOKS 清场）。"""
    _CHECK_MASTERED_HOOKS.append(fn)
    return fn


def register_check_complete(fn: HookFn) -> HookFn:
    """注册检完成钩子（T-061：checks_done 账；mastered 同检再发判过钩子）。"""
    _CHECK_COMPLETE_HOOKS.append(fn)
    return fn


def register_lp_completed(fn: HookFn) -> HookFn:
    """注册学完钩子（T-061：study_minutes 账）。"""
    _LP_COMPLETED_HOOKS.append(fn)
    return fn


def register_review_due(fn: HookFn) -> HookFn:
    """注册到期钩子（T-072 dispatch 触发；T-091 站内通知订阅）。"""
    _REVIEW_DUE_HOOKS.append(fn)
    return fn


async def emit_check_mastered(lp: dict[str, Any]) -> None:
    """mastered 事务内触发全部订阅钩子（T-054 rule 2c）。"""
    for fn in _CHECK_MASTERED_HOOKS:
        await fn(lp)


async def emit_check_complete(payload: dict[str, Any]) -> None:
    """检完成事务内触发（每个 check 恰一次，T-061 rule 2）。"""
    for fn in _CHECK_COMPLETE_HOOKS:
        await fn(payload)


async def emit_lp_completed(lp: dict[str, Any]) -> None:
    """学完事务内触发（T-026 complete 事务内逐次）。"""
    for fn in _LP_COMPLETED_HOOKS:
        await fn(lp)


async def emit_review_due(lp: dict[str, Any]) -> None:
    """复习到期事务内触发（T-072 rule 2；T-091 接站内通知，占位=无订阅）。"""
    for fn in _REVIEW_DUE_HOOKS:
        await fn(lp)
