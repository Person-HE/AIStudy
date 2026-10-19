"""decompose 拆解任务（T-023；flows §3 决策点③，#10/#46/#11）。

Goal → LearningPath → Plan(周) → ChecklistItem(日) → KnowledgePoint(挂目标专属 KB)
→ LearningPoint(3~10min) + checklist_item_lp 关联（周一..周日平铺）。

映射表（业务规则→实现位置，02-ding-domain.md T-023）：
- 规则1 入口 → enqueue_decompose()（goals router POST /goals 触发，T-024）
- 规则2a purpose=decompose + schema {kp_list:[{kp_title,lp_list:[{lp_title,est_minutes}]}]}
  → _split()；AI 忽略 est_minutes（R1：默认节奏 3/5/10 取 3）→ _normalize_est()
- 规则2b KP≥1、每 KP 下 LP≥1；0→DECOMPOSE_FAILED(#11) 且事务回滚不落半截
  → _validate_counts()（开 tx 前抛出；落库仅在 _persist() 的 tx 内）
- 规则2c 落 learning_path(kp_order 按 AI 顺序)/plan(week_start=本周一, CHECK 周一)/
  checklist_item(周一..周日 7 天)/knowledge_point(kb_id=goal 专属库)/
  learning_point(status=未学)/checklist_item_lp(平铺：LP 全序按日轮转)
  → _persist()
- 规则2d 拆解完成守卫(#46)：某 lp est_minutes>10 → 强制继续拆（浓缩重试 1 次）；
  仍不达标→DECOMPOSE_NOT_ATOMIC(#10)；「kp 仍可拆」由 decompose.txt 模板约定 AI 自审
  → _guard_reatomic()
- 规则4 防重：同 goal 存在 pending/running decompose job → 复用原 job_id
  → enqueue_decompose() 事务内先查后写
- 规则3（GET /goals decompose.status 由 job_task 推导）与规则5（/today 未 ready 空态）
  属 T-024/T-025 实现体，本任务保证 last_error 存错误码名（T-008 口径）供其消费。
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field, ValidationError

from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs import queue
from app.jobs.types import JobType
from app.jobs.worker import register

EST_DEFAULT = 3  # R1：AI 忽略/越下界 est_minutes 时默认节奏取 3
EST_MAX = 10  # domain-model CHECK 3..10；>10 触发守卫 #46
_ISO = "%Y-%m-%dT%H:%M:%SZ"


class LpItem(BaseModel):
    """决策点③ schema 叶子：{lp_title, est_minutes}；est 允许缺省（R1 默认节奏）。"""

    lp_title: str
    est_minutes: Optional[int] = None


class KpItem(BaseModel):
    kp_title: str
    lp_list: list[LpItem] = Field(default_factory=list)


class DecomposeOut(BaseModel):
    """任务规则 2a 指定 schema（字段名逐字对齐，禁止漂移）。"""

    kp_list: list[KpItem]


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


def _this_week_monday() -> date:
    today = datetime.now(timezone.utc).date()
    return today - timedelta(days=today.weekday())


def _normalize_est(lp: LpItem) -> int:
    """AI 忽略 est_minutes（None/非数字）或低于下界 → 默认节奏取 3；>10 原样留给守卫 #46。"""
    est = lp.est_minutes
    if est is None or est < EST_DEFAULT:
        return EST_DEFAULT
    return est


def _collect_lps(out: DecomposeOut) -> list[dict[str, Any]]:
    """展平为落库序列：{kp_order_idx, lp_order_idx, kp_title, lp_title, est}。"""
    flat: list[dict[str, Any]] = []
    for ki, kp in enumerate(out.kp_list):
        for li, lp in enumerate(kp.lp_list):
            flat.append(
                {
                    "kp_index": ki,
                    "lp_index": li,
                    "kp_title": kp.kp_title,
                    "lp_title": lp.lp_title,
                    "est": _normalize_est(lp),
                }
            )
    return flat


def _validate_counts(out: DecomposeOut, *, stage: str) -> None:
    """规则 2b：KP≥1、每 KP 下 LP≥1；违反→DECOMPOSE_FAILED(#11)。"""
    if not out.kp_list or any(not kp.lp_list for kp in out.kp_list):
        raise AppError(ErrorCode.DECOMPOSE_FAILED, details={"stage": stage})


async def _split(goal_ctx: dict[str, Any], *, condense_hint: Optional[str] = None) -> DecomposeOut:
    """规则 2a：purpose=decompose 唯一出口调用（ai_core，禁直连模型）。"""
    content = json.dumps(goal_ctx, ensure_ascii=False)
    if condense_hint:
        content = f"[浓缩重拆指令]\n{condense_hint}\n\n[当前拆解结果]\n{content}"
    resp = await call_llm(
        Purpose.DECOMPOSE, [{"role": "user", "content": content}], schema=DecomposeOut
    )
    parsed = resp.parsed
    if not isinstance(parsed, DecomposeOut):  # transport 未走 schema 的兜底（真解析）
        from app.ai_core.schemas import extract_json

        parsed = DecomposeOut.model_validate(extract_json(resp.text))
    return parsed


def _over_budget(out: DecomposeOut) -> list[str]:
    """守卫 #46 判据：est_minutes>10 的小点（AI 显式超限）。"""
    return [
        f"{kp.kp_title}/{lp.lp_title}={lp.est_minutes}"
        for kp in out.kp_list
        for lp in kp.lp_list
        if lp.est_minutes is not None and lp.est_minutes > EST_MAX
    ]


async def _guard_reatomic(out: DecomposeOut, goal_ctx: dict[str, Any]) -> DecomposeOut:
    """规则 2d：存在超预算小点 → 强制继续拆（浓缩重试 1 次）；仍不达标→#10。"""
    over = _over_budget(out)
    if not over:
        return out
    hint = (
        "以下小点超过 10 分钟，必须继续拆分到 3~10 分钟；同时自查每个知识点是否仍可拆，"
        "仍可拆的一并拆开，重新输出整棵树：" + "；".join(over)
    )
    retry_ctx = {**goal_ctx, "previous": out.model_dump()}
    retry = await _split(retry_ctx, condense_hint=hint)
    try:
        _validate_counts(retry, stage="retry")
    except AppError as exc:
        raise AppError(ErrorCode.DECOMPOSE_NOT_ATOMIC, details={"over_budget": over}) from exc
    if _over_budget(retry):
        raise AppError(ErrorCode.DECOMPOSE_NOT_ATOMIC, details={"over_budget": over})
    return retry


async def _load_goal(goal_id: int) -> dict[str, Any]:
    goal = await db.q_one(
        "SELECT id, description, source_text, diagnostic_id, kb_id FROM goal "
        "WHERE id=:gid AND user_id=:user_id AND deleted_at IS NULL",
        {"gid": goal_id},
    )
    if goal is None:
        raise AppError(ErrorCode.GOAL_NOT_FOUND, details={"goal_id": goal_id})
    return goal


async def _diagnostic_brief(goal: dict[str, Any]) -> Optional[dict[str, Any]]:
    """决策点③输入=诊断结果（flows §3）；无诊断行则为 None（拆解仍按 goal 进行）。"""
    if not goal["diagnostic_id"]:
        return None
    row = await db.q_one(
        "SELECT level_assess, score, advice FROM diagnostic_result "
        "WHERE id=:did AND user_id=:user_id AND deleted_at IS NULL",
        {"did": goal["diagnostic_id"]},
    )
    return row


async def _persist(goal: dict[str, Any], out: DecomposeOut) -> dict[str, Any]:
    """规则 2c：单事务全量落库——任一步失败整体回滚（不落半截数据）。"""
    flat = _collect_lps(out)
    now = _utc_now()
    monday = _this_week_monday()
    async with db.tx():
        path = await db.q_one(
            "INSERT INTO learning_path (user_id, goal_id, kp_order, created_at) "
            "VALUES (:user_id, :gid, '[]', :now) RETURNING id",
            {"gid": goal["id"], "now": now},
        )
        path_id = path["id"]
        plan = await db.q_one(
            "INSERT INTO plan (user_id, path_id, week_start, created_at) "
            "VALUES (:user_id, :pid, :week_start, :now) RETURNING id",
            {
                "pid": path_id,
                "week_start": monday.isoformat(),
                "now": now,
            },
        )
        plan_id = plan["id"]
        # 周一..周日 7 条日清单
        items: list[dict[str, Any]] = []
        for i in range(7):
            got = await db.q_one(
                "INSERT INTO checklist_item (user_id, plan_id, date, done, created_at) "
                "VALUES (:user_id, :pid, :date, 0, :now) RETURNING id",
                {
                    "pid": plan_id,
                    "date": (monday + timedelta(days=i)).isoformat(),
                    "now": now,
                },
            )
            items.append({"id": got["id"], "used": 0})
        # KP 按 AI 顺序落库并挂目标专属 KB（kb_id NOT NULL——POST /goals 同步建库）
        if not goal["kb_id"]:
            raise AppError(ErrorCode.DECOMPOSE_FAILED, details={"reason": "goal 无专属知识库"})
        kp_ids: list[int] = []
        for ki, kp in enumerate(out.kp_list):
            got = await db.q_one(
                "INSERT INTO knowledge_point (user_id, kb_id, title, summary, order_index, created_at) "
                "VALUES (:user_id, :kb, :title, '', :oi, :now) RETURNING id",
                {"kb": goal["kb_id"], "title": kp.kp_title, "oi": ki + 1, "now": now},
            )
            kp_ids.append(got["id"])
        await db.execute(
            "UPDATE learning_path SET kp_order=:order WHERE id=:pid AND user_id=:user_id",
            {"pid": path_id, "order": json.dumps(kp_ids)},
        )
        # LP 全序按日轮转平铺（周一..周日），status=未学
        per_day_order: list[int] = [0] * 7
        lp_ids: list[int] = []
        for idx, f in enumerate(flat):
            lp = await db.q_one(
                "INSERT INTO learning_point "
                "(user_id, kp_id, title, est_minutes, status, order_index, created_at) "
                "VALUES (:user_id, :kp, :title, :est, '未学', :oi, :now) RETURNING id",
                {
                    "kp": kp_ids[f["kp_index"]],
                    "title": f["lp_title"],
                    "est": f["est"],
                    "oi": f["lp_index"] + 1,
                    "now": now,
                },
            )
            lp_ids.append(lp["id"])
            day = idx % 7
            item = items[day]
            per_day_order[day] += 1
            await db.execute(
                "INSERT INTO checklist_item_lp "
                "(user_id, checklist_item_id, learning_point_id, order_index) "
                "VALUES (:user_id, :ci, :lp, :oi)",
                {"ci": item["id"], "lp": lp["id"], "oi": per_day_order[day]},
            )
    return {
        "path_id": path_id,
        "plan_id": plan_id,
        "kp_ids": kp_ids,
        "lp_ids": lp_ids,
        "week_start": monday.isoformat(),
    }


async def handle(job_id: int, payload: Any) -> None:
    """worker 任务体：读 goal→决策点③→守卫→单事务落库。"""
    if isinstance(payload, str):
        payload = json.loads(payload)
    goal_id = int((payload or {}).get("goal_id", 0))
    goal = await _load_goal(goal_id)
    diag = await _diagnostic_brief(goal)
    goal_ctx = {
        "goal": goal["description"],
        "source_text": goal["source_text"] or "",
        "diagnostic": diag,
    }
    out = await _split(goal_ctx)
    _validate_counts(out, stage="first")
    out = await _guard_reatomic(out, goal_ctx)
    result = await _persist(goal, out)
    await db.execute(
        "UPDATE job_task SET payload=:p WHERE id=:jid AND user_id=:user_id",
        {
            "jid": job_id,
            "p": json.dumps({**(payload or {}), "result": result}, ensure_ascii=False),
        },
    )


async def enqueue_within_tx(goal_id: int) -> int:
    """防重内核（须在既有事务内调用，db.tx 禁嵌套）：先查同 goal pending/running → 复用，否则新增。"""
    rows = await db.q(
        "SELECT id, payload FROM job_task "
        "WHERE type=:t AND status IN ('pending','running') AND user_id=:user_id",
        {"t": JobType.DECOMPOSE.value},
    )
    for r in rows:
        try:
            p = json.loads(r["payload"]) if r["payload"] else {}
        except json.JSONDecodeError:
            continue
        if int(p.get("goal_id", -1)) == int(goal_id):
            return r["id"]
    return await queue.enqueue(JobType.DECOMPOSE.value, {"goal_id": goal_id})


async def enqueue_decompose(goal_id: int) -> int:
    """规则 4 防重：同 goal 已有 pending/running decompose job → 复用原 job_id（事务内先查后写）。"""
    async with db.tx():
        return await enqueue_within_tx(goal_id)


register(JobType.DECOMPOSE.value, handle)


__all__ = [
    "DecomposeOut",
    "KpItem",
    "LpItem",
    "handle",
    "enqueue_decompose",
    "enqueue_within_tx",
    "EST_DEFAULT",
    "EST_MAX",
]
