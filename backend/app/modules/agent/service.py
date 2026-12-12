"""agent service（核对面门面）：提案台账 + 工具面 + 确认链 + B 轨读口（只读面零写）。"""
from __future__ import annotations

from typing import Any

from app.core import db, notify
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.agent import policy, tools
from app.modules.agent.schema import ConfirmOut


async def read_policy_int(key: str, default: int) -> int:
    """B 轨 int 键运行期读值门面（S4-B；monitoring 等消费面唯一入口，一.14）。"""
    return await policy.read_policy_int(key, default)


# 确认档执行体文案表（S6：按 key_name 分流；引导性动作，零学习态写入）
_CONFIRM_COPY: dict[str, tuple[str, str]] = {
    "action:recheck_confirm": (
        "该复诊一下了",
        "本周还没检验过，去诊断页做次复诊，看看掌握情况——几分钟就好",
    ),
    "action:replan_confirm": (
        "计划可以松一松",
        "本周完成得不多，去计划页把剩余小点挪到合适的日子，按自己的节奏来",
    ),
}


async def confirm_proposal(proposal_id: int, confirm_ok: bool) -> dict[str, Any]:
    """S4-A 确认档执行链（一.19：确认档须用户确认）。

    - 404 #2：提案不存在；幂等面：已执行 → executed=True（不重复执行）；
    - 409 #29：非确认档提案（自动档已由循环执行，无确认语义）；
    - 400 #39：confirm_ok 未显式为 true（T-102 危险操作确认闸先例）；
    - 执行体：复诊引导通知（引导性，零学习态写入）+ executed=1（同事务台账闭环）。
    """
    row = await db.q_one(
        "SELECT id, autonomy_level, key_name, executed FROM adaptation_log "
        "WHERE id = :pid AND user_id = :user_id AND deleted_at IS NULL",
        {"pid": proposal_id},
    )
    if row is None:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"proposal_id": proposal_id})
    if row["executed"]:
        return ConfirmOut(id=int(row["id"]), executed=True, idempotent=True).model_dump()
    if row["autonomy_level"] != "confirm":
        raise AppError(
            ErrorCode.INVALID_STATE_TRANSITION,
            details={"proposal_id": proposal_id, "autonomy": row["autonomy_level"]},
        )
    if confirm_ok is not True:
        raise AppError(ErrorCode.CONFIRM_REQUIRED, details={"proposal_id": proposal_id})
    async with db.tx():
        title, text = _CONFIRM_COPY.get(
            str(row["key_name"]), ("智能体提案已确认", "按提案内容执行")
        )
        await notify.notify(
            "inapp", title, text, {"type": "agent", "id": int(row["id"])}
        )
        cur = await db.execute(
            "UPDATE adaptation_log SET executed = 1 WHERE id = :pid AND user_id = :user_id "
            "AND executed = 0",
            {"pid": row["id"]},
        )
        if cur.rowcount != 1:  # 并发确认窗口（理论不可达：单连接 tx 串行）
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION, details={"proposal_id": proposal_id}
            )
    return ConfirmOut(id=int(row["id"]), executed=True, idempotent=False).model_dump()


def list_tool_defs() -> list[dict[str, Any]]:
    """工具注册表投影（key/label/autonomy/note；一.19 三档面）。"""
    return [
        {
            "key": t.key,
            "label": t.label,
            "autonomy": t.autonomy,
            "note": t.note,
        }
        for t in tools.TOOLS.values()
    ]


async def list_proposals(limit: int) -> dict[str, Any]:
    """最近 limit 条提案（id 降序）；total=本次返回条数。零写。"""
    rows = await db.q(
        "SELECT id, autonomy_level, key_name, old_value, new_value, reason, trigger_state, "
        "executed, created_at FROM adaptation_log "
        "WHERE user_id = :user_id AND deleted_at IS NULL ORDER BY id DESC LIMIT :lim",
        {"lim": int(limit)},
    )
    items = [
        {
            "id": int(r["id"]),
            "autonomy_level": r["autonomy_level"],
            "key_name": r["key_name"],
            "old_value": r["old_value"],
            "new_value": r["new_value"],
            "reason": r["reason"],
            "trigger_state": r["trigger_state"],
            "executed": bool(r["executed"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]
    return {"items": items, "total": len(items)}
