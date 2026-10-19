"""幂等副作用注册表（T-041 规则 4；constitution 一.16）。

权威清单 = interaction-spec §5 GET lesson 行「幂等副作用完整清单」，四条逐字落位。
GET lesson 的隐式/幂等副作用**必须全部来自本清单**（红线：未文档化即违例——
注册表是「可枚举仅清单内条目」的审计锚点，新副作用必须先补 interaction-spec §5
原文再进本清单）。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IdempotentSideEffect:
    """一条已文档化的幂等副作用（可枚举面：id+端点+里描述）。"""

    key: str
    endpoint: str
    description: str


IDEMPOTENT_SIDES: frozenset[IdempotentSideEffect] = frozenset(
    {
        IdempotentSideEffect(
            key="lesson-status-implicit-migrate",
            endpoint="GET /points/{lp_id}/lesson",
            description="状态隐式迁移：首访 未学→学习中、点「重新学」需复习→学习中（白名单边①/⑧），重复访问不重复迁移",
        ),
        IdempotentSideEffect(
            key="lesson-enqueue-gen-text",
            endpoint="GET /points/{lp_id}/lesson",
            description="content 为空 → enqueue gen_text（幂等，已有 pending/running 不重复入队；failed 不自动重排，重试走 POST lesson/media {text}）",
        ),
        IdempotentSideEffect(
            key="lesson-enqueue-media",
            endpoint="GET /points/{lp_id}/lesson",
            description="无 media 行 → enqueue gen_video/gen_animation（幂等防抖，同 payload 复用 job_id）",
        ),
        IdempotentSideEffect(
            key="me-first-visit-create-user",
            endpoint="GET /me",
            description="首访建号（security §2、architecture §3 get_or_create_local_user）",
        ),
    }
)

LESSON_SIDE_KEYS = frozenset(
    {"lesson-status-implicit-migrate", "lesson-enqueue-gen-text", "lesson-enqueue-media"}
)

__all__ = ["IdempotentSideEffect", "IDEMPOTENT_SIDES", "LESSON_SIDE_KEYS"]