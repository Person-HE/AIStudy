"""jobs/tasks/agent_cycle（S2）：智能体影子循环自续任务（一.19 影子先行）。

- 每 10 分钟一个周期（AGENT_CYCLE_INTERVAL_MIN，A 轨 · S2 增补）：执行完自续
  enqueue_scheduled_next（next_run_at=now+10min）；ensure_schedule() 启动引导
  先查无 pending/running 才补一期（重启不重复，同 review_dispatch 先例）。
- 任务体：agent.cycle.run_cycle()——读 learner 状态 → 规则提案 → 只写
  adaptation_log（executed=0），零执行（policy_rule/干预/通知面零触碰）。
- 失败 3 次 job failed 终态（worker _mark_failed 通用曲线）。
"""
from __future__ import annotations

from typing import Any

from app.config import constants as C
from app.core import db
from app.jobs import queue
from app.jobs.types import JobType
from app.modules.agent import cycle

_PENDING_SELF_SQL = (
    "SELECT id FROM job_task WHERE user_id = :user_id AND type = :jt "
    "AND status IN ('pending','running')"
)


async def ensure_schedule() -> int:
    """启动引导（lifespan）：无 in-flight 影子循环才补一期；返回 job_id。"""
    en_route = await db.q_one(_PENDING_SELF_SQL, {"jt": JobType.AGENT_CYCLE.value})
    if en_route is not None:
        return int(en_route["id"])
    return await queue.enqueue_scheduled_next(
        JobType.AGENT_CYCLE.value, C.AGENT_CYCLE_INTERVAL_MIN
    )


async def handle_agent_cycle(job_id: int, payload: Any) -> None:
    """影子循环一期：run_cycle（只记不执行）→ 自续下一期。"""
    await cycle.run_cycle()
    await queue.enqueue_scheduled_next(
        JobType.AGENT_CYCLE.value, C.AGENT_CYCLE_INTERVAL_MIN
    )


# 模块导入期注册（main.py 导入即 register 约定）。
from app.jobs import worker  # noqa: E402

worker.register(JobType.AGENT_CYCLE.value, handle_agent_cycle)
