"""check service（T-051 开检与模式选用；契约 §6、flows §6.1、B21/D7）。

映射表（05-checking-domain.md T-051 业务规则→实现位置）：
- 规则 1：POST /points/{lp_id}/checks（单 lp 在路径，B2.10）——lp 存在性 #30（与
  lesson/complete 同口径），status≠待检→422 #1（CHECK_STATUS_INVALID 语义复用 #1，
  B13#12；复习检走 reviews 通道不走本端点）。
- 规则 2：mode 省略→AI 决策点⑤（purpose=judge，schema=ModePlan 强制结构化——
  constitution 二.3）按 flows §6.1 判定表自动选（概念→费曼/苏格拉底、技能→quiz、
  低动机→game），mode_source="ai"；传 mode→mode_source="user"（AI 不再改判）。
- 规则 3：同 lp 已有 running 会话→409 #25 CHECK_ALREADY_RUNNING（details 附
  check_id/mode 供续）。
- 规则 5（B21 模式可切，契约 §6 例外条款=D7 背书）：带 mode 且与 running 会话
  当前 mode 不同→同 tx 更新 mode/mode_source="user" + 重生成新模式 content，
  返回同一 check_id（200 幂等更新，不新建不 409）；已产生 transcript 不动（已答题保留）。
- 规则 6：finished 会话无 running 残留，走正常新建路径（判定后模式不可回改）。
- content 四模式字段级（契约 §6 B1）：socratic/feynman {opening}；quiz {questions}；
  game {game_type, questions}——判定键 answer_index 落 content（服务端），响应剥除。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Optional

from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.check.schema import CheckMode, ModePlan

_ISO = "%Y-%m-%dT%H:%M:%SZ"
_PLAN_CTX_MAX = 2000  # ⑤ 输入面截断（qa/diagnosis 上下文同口径）
_MODE_VALUES = ("socratic", "feynman", "quiz", "game")
_SSE_MODES = ("socratic", "feynman")


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


def _coerce_mode(mode: Optional[str]) -> Optional[str]:
    """路径/请求入口的 mode 字面校验（422 #1 全局口径；非法枚举不入业务层）。"""
    if mode is None:
        return None
    if mode not in _MODE_VALUES:
        raise AppError(
            ErrorCode.VALIDATION_ERROR, details={"field": "mode", "value": mode}
        )
    return mode


def _public_content(content_obj: dict[str, Any]) -> dict[str, Any]:
    """剥判定键（契约 §6 注：answer_index 不下发客户端，防作弊面）。"""
    pub = dict(content_obj)
    if pub.get("questions") is not None:
        pub["questions"] = [
            {k: v for k, v in q.items() if k != "answer_index"} for q in pub["questions"]
        ]
    return pub


def _safe_public(content_text: str) -> dict[str, Any]:
    try:
        return _public_content(json.loads(content_text))
    except json.JSONDecodeError:  # pragma: no cover - 落库 JSON 由同函数生成
        return {}


async def _lp_row(lp_id: int) -> dict[str, Any]:
    row = await db.q_one(
        "SELECT lp.id, lp.title, lp.status, lp.content, kp.title AS kp_title, kp.summary "
        "FROM learning_point lp JOIN knowledge_point kp ON kp.id = lp.kp_id "
        "WHERE lp.id = :lp AND lp.user_id = :user_id AND lp.deleted_at IS NULL",
        {"lp": lp_id},
    )
    if row is None:
        raise AppError(ErrorCode.LP_NOT_FOUND, details={"lp_id": lp_id})  # #30
    return dict(row)


def _plan_payload(row: dict[str, Any]) -> str:
    """决策点⑤输入：lp/kp 概要 + 正文截断（qa 上下文同口径 ≤2000）。"""
    ctx = {
        "lp_title": row["title"],
        "kp_title": row["kp_title"],
        "kp_summary": row["summary"],
        "content": (row["content"] or "")[:_PLAN_CTX_MAX],
    }
    return json.dumps(ctx, ensure_ascii=False)


async def _plan_content(row: dict[str, Any], override: Optional[str]) -> ModePlan:
    """决策点⑤：purpose=judge 结构化输出 mode+按模式的内容体（flows §6.1 判定表）。"""
    header = "具体任务：开检模式选用"
    if override is not None:
        # 用户覆盖：AI 不改判 mode，只按该模式出内容（flows §6.1 注 R3）
        header += f"（用户已指定模式={override}，mode 必须取该值）"
    resp = await call_llm(
        Purpose.JUDGE,
        [{"role": "user", "content": f"{header}\n{_plan_payload(row)}"}],
        schema=ModePlan,
    )
    plan: ModePlan = resp.parsed  # type: ignore[assignment]
    if override is not None and plan.mode != override:
        # 结构有效但违背覆盖语义 = 输出不合面（#23，call_llm 的 schema 重试已在前面）
        raise AppError(
            ErrorCode.AI_OUTPUT_INVALID, details={"mode": plan.mode, "expect": override}
        )
    _validate_plan(plan)
    return plan


def _validate_plan(plan: ModePlan) -> None:
    """业务面完备性守卫（schema 之外的语义缺口 → #23 AI_OUTPUT_INVALID，不 fabricated）。"""
    if plan.mode == "quiz" and not plan.questions:
        raise AppError(ErrorCode.AI_OUTPUT_INVALID, details={"need": "questions"})
    if plan.mode == "game":
        if not plan.game_type:  # game_type 无缺省兜底（契约 §6 必须下发）
            raise AppError(ErrorCode.AI_OUTPUT_INVALID, details={"need": "game_type"})
        if not plan.questions:
            raise AppError(ErrorCode.AI_OUTPUT_INVALID, details={"need": "questions"})
    if plan.mode in _SSE_MODES and not (plan.opening or "").strip():
        raise AppError(ErrorCode.AI_OUTPUT_INVALID, details={"need": "opening"})
    for q in plan.questions or []:
        if q.answer_index >= len(q.options):
            raise AppError(
                ErrorCode.AI_OUTPUT_INVALID,
                details={"qid": q.qid, "issue": "answer_index 越界"},
            )


def _store_content(plan: ModePlan) -> str:
    """content 落库（含判定键），qid 重排为 q1..qN 防碰撞（判定键比对一致口径）。"""
    obj: dict[str, Any] = {"mode": plan.mode}
    if plan.mode == "game":
        obj["game_type"] = plan.game_type
    if plan.mode in _SSE_MODES:
        obj["opening"] = plan.opening
    if plan.questions:
        obj["questions"] = [
            {
                "qid": f"q{i + 1}",
                "stem": q.stem,
                "options": list(q.options),
                "answer_index": q.answer_index,
            }
            for i, q in enumerate(plan.questions)
        ]
    return json.dumps(obj, ensure_ascii=False)


async def _running_session(lp_id: int) -> Optional[dict[str, Any]]:
    """同 lp 最近一条 running（互斥只看 running；aborted/finished 不占——T-055 口径）。"""
    row = await db.q_one(
        "SELECT id, mode, mode_source, content FROM check_session "
        "WHERE lp_id = :lp AND user_id = :user_id AND status = 'running' "
        "AND deleted_at IS NULL ORDER BY id DESC",
        {"lp": lp_id},
    )
    return dict(row) if row is not None else None


async def start_check(lp_id: int, mode: Optional[str]) -> dict[str, Any]:
    """规则 1~5；返回 {**契约体, created}——router 按 created 决定 201/200。"""
    row = await _lp_row(lp_id)
    new_mode = _coerce_mode(mode)
    running = await _running_session(lp_id)

    # 规则 5（B21）：running + 带新 mode → 同 check_id 幂等更新（200）
    if running is not None:
        if new_mode is not None and new_mode != running["mode"]:
            plan = await _plan_content(row, override=new_mode)
            async with db.tx():
                cur = await db.execute(
                    "UPDATE check_session SET mode = :m, mode_source = 'user', "
                    "content = :c WHERE id = :cid AND lp_id = :lp "
                    "AND user_id = :user_id AND status = 'running'",
                    {"m": plan.mode, "c": _store_content(plan), "cid": running["id"],
                     "lp": lp_id},
                )
                if cur.rowcount != 1:  # 并发窗口（会话恰被 abort/finish）→ 回落互斥面
                    raise AppError(ErrorCode.CHECK_ALREADY_RUNNING, details={"lp_id": lp_id})
            return {
                "check_id": running["id"],
                "mode": plan.mode,
                "mode_source": "user",
                "content": _safe_public(_store_content(plan)),
                "created": False,
            }
        # 不带 mode 或 mode 相同的重复开检 → 409 #25（check_id 供续）
        raise AppError(
            ErrorCode.CHECK_ALREADY_RUNNING,  # #25
            details={"check_id": running["id"], "mode": running["mode"]},
        )

    # 规则 1.b：非待检 → 422 #1（CHECK_STATUS_INVALID 复用 B13#12 语义）
    if row["status"] != "待检":
        raise AppError(
            ErrorCode.VALIDATION_ERROR,
            message="当前小点不在待检状态，无法开检（复习检走复习通道）",
            details={"lp_id": lp_id, "from": row["status"]},
        )

    plan = await _plan_content(row, override=new_mode)
    source = "user" if new_mode is not None else "ai"
    now = _utc_now()
    content = _store_content(plan)
    async with db.tx():
        # 状态机边 ③（domain-model §4：进入检）——检仅从待检开启（T-055 rule 1 同源）；
        # 与建会话同 tx（并发竞态下 update_lp_status 白名单硬闸（#29）兜底）。
        from app.core.status_machine import update_lp_status

        await update_lp_status(lp_id, "检中")
        cur = await db.execute(
            "INSERT INTO check_session "
            "(user_id, lp_id, mode, mode_source, status, content, started_at, created_at) "
            "VALUES (:user_id, :lp, :m, :ms, 'running', :c, :now, :now)",
            {"lp": lp_id, "m": plan.mode, "ms": source, "c": content, "now": now},
        )
        cid = int(cur.lastrowid)
    return {
        "check_id": cid,
        "mode": plan.mode,
        "mode_source": source,
        "content": _safe_public(content),
        "created": True,
    }
