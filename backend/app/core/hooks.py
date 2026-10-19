"""core/hooks（T-054 技术动作 1）：检域掌握钩子注册表。

判过（mastered）钩子订阅位：T-071 复习排期、T-061 记录/成就、T-025 checklist 级联。
- emit 恰一次：由调用方事务内单次触发（rule 2c）＋ complete 幂等守卫（rule 4：已
  finished 的重放不进迁移分支）共同保证；单个订阅方的幂等由其自身任务契约负责。
- 订阅方注册需幂等（重复 complete 不重入 loop——T-054 验收「钩子只跑一次」）。
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable

HookFn = Callable[[dict[str, Any]], Awaitable[None]]

_CHECK_MASTERED_HOOKS: list[HookFn] = []


def register_check_mastered(fn: HookFn) -> HookFn:
    """注册判过钩子（模块导入期注册；测试可用 reset_check_hooks 清场）。"""
    _CHECK_MASTERED_HOOKS.append(fn)
    return fn


async def emit_check_mastered(lp: dict[str, Any]) -> None:
    """mastered 事务内触发全部订阅钩子（T-054 rule 2c）。"""
    for fn in _CHECK_MASTERED_HOOKS:
        await fn(lp)
