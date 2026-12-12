"""任务类型枚举（T-008 规则 3；ops §3 任务表）。

12 种类型与 ops-design §3 一一对应。export_* 为用户触发的同步流式口径（不进队列），
此处登记仅为 ops §3 表完整与错误码 #41 可追踪（T-008 仅注册枚举+空壳，任务体由各域实现）。
"""
from __future__ import annotations

from enum import Enum


class JobType(str, Enum):
    PARSE_DOC = "parse_doc"
    EXPAND_DOC = "expand_doc"
    GEN_VIDEO = "gen_video"
    GEN_ANIMATION = "gen_animation"
    GEN_TEXT = "gen_text"
    DECOMPOSE = "decompose"
    REVIEW_DISPATCH = "review_dispatch"
    NOTICE_DISPATCH = "notice_dispatch"
    BACKUP = "backup"
    PURGE_SOFT_DELETED = "purge_soft_deleted"
    HEALTH_PRINT = "health_print"  # T-106：10min 控制台摘要（ops §8 D6 定值）
    AGENT_CYCLE = "agent_cycle"  # S2：智能体影子循环（10min 自续；只记提案不执行）
    EXPORT = "export"  # export_*：同步流式，不进队列（仅登记）


# 调度类（定时触发）：review_dispatch / notice_dispatch / backup / purge_soft_deleted / health_print
SCHEDULED_TYPES = frozenset(
    {
        JobType.REVIEW_DISPATCH,
        JobType.NOTICE_DISPATCH,
        JobType.BACKUP,
        JobType.PURGE_SOFT_DELETED,
        JobType.HEALTH_PRINT,
        JobType.AGENT_CYCLE,
    }
)

__all__ = ["JobType", "SCHEDULED_TYPES"]
