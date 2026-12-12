"""agent cycle（S2 影子 → S3 自动档放权）：智能体单循环体——读状态→规则提案→执行分流。

- 一.19 分档放权（S0 修订 4；S3 起自动档可直调）：自动档提案（通知类/B 轨登记类）
  在**同一事务内**执行（tools 执行体）并置 executed=1；确认档提案保持 executed=0
  （S4 承接确认链）；禁止档在分流层拒绝（tools._FORBIDDEN_LABEL）。
- 循环体（纯规则，无 LLM）：
  1. learner.service.latest_state()——读学习者模型落库面（最新 state_snapshot，
     learner 域读口；无快照 → 本期空转）；
  2. 会话态 → 提案规则表（定值常量，优先级 frustrated > fatigued > distracted）：
       frustrated → action:suggest_companion（陪伴话术提案，自动档）
       fatigued   → action:suggest_break（休息建议提案，自动档）
       distracted → policy:HINT_COOLDOWN_MS（B 轨键影子调参预演：new_value=现行
                    constants 值，验证「状态→调参」通路可回放，不真调）
       flow/normal → 不提案（专注不打扰）
  3. 去重护栏：同 (key_name, trigger_state) 当日（UTC 日界）已有提案（无论 executed）
     → 跳过（10min 自续周期不刷屏；状态跃迁后产生新提案）。
- 数据源全部经 learner service（一.14）；唯一落库面=adaptation_log（S0 修订 1 授权表）。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from app.config import constants as C
from app.core import db
from app.modules.agent import tools
from app.modules.learner import service as learner_service
from app.modules.plans import service as plans_service
from app.modules.records import service as records_service

_ISO = "%Y-%m-%dT%H:%M:%SZ"

# 提案规则表（会话态 → (key_name, new_value, autonomy)；new_value=None=动作类提案）
_PROPOSAL_RULES: dict[str, tuple[str, str | None, str]] = {
    "frustrated": ("action:suggest_companion", None, "auto"),
    "fatigued": ("action:suggest_break", None, "auto"),
    "distracted": ("policy:HINT_COOLDOWN_MS", str(C.HINT_COOLDOWN_MS), "auto"),
}
# 优先级降序（单循环至多一条提案）
_PRIORITY: tuple[str, ...] = ("frustrated", "fatigued", "distracted")

# 自动档执行分流（S3 放权）：提案 key_name → 工具注册表 key（执行体在 tools.py）
_AUTO_EXECUTORS: dict[str, str] = {
    "action:suggest_companion": "notify_companion",
    "action:suggest_break": "notify_break",
    "policy:HINT_COOLDOWN_MS": "adjust_policy_b",
}

_REASON_TEMPLATES = {
    "frustrated": "影子提案：会话态受挫（focus={focus}/engagement={eng}），建议陪伴话术（不执行）",
    "fatigued": "影子提案：会话态疲劳（fatigue={fatigue}），建议休息提示（不执行）",
    "distracted": (
        "影子提案：会话态易分心（focus={focus}/engagement={eng}），"
        "预演 B 轨提示冷却调参通路（值=现行默认，不执行）"
    ),
}
_RECHECK_CONFIRM_REASON = (
    "确认档提案：本周尚无检验（已掌握 {pm} 点），建议复诊自查（须用户确认后执行）"
)
_REPLAN_CONFIRM_REASON = (
    "确认档提案：本周完成率偏低（{done}/{total}，已到周中），"
    "建议调整计划节奏（须用户确认后执行——仅发引导通知，不自动改动计划）"
)

# S6 replan 提案信号阈值（定值常量，非调节面）：周项 ≥5 且完成率 <30% 且 ≥ 周四
_REPLAN_TOTAL_MIN = 5
_REPLAN_RATE_MAX = 0.3
_REPLAN_MIN_WEEKDAY = 3  # 周四（weekday 0=周一）


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


def _pick_state(snapshot: dict[str, Any]) -> str | None:
    """按优先级取首个命中提案规则的会话态（无命中 → None）。"""
    for s in _PRIORITY:
        if snapshot["session_state"] == s:
            return s
    return None


async def _has_today_dup(key_name: str, trigger_state: str) -> bool:
    """当日（UTC 日界）同键同触发态已有提案（无论 executed）→ True（去重护栏）。

    S3 放权后 executed 恒为 1，去重面必须与执行位无关——否则每期重复提案。
    """
    day_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    ).strftime(_ISO)
    row = await db.q_one(
        "SELECT id FROM adaptation_log WHERE user_id = :user_id AND key_name = :k "
        "AND trigger_state = :s AND created_at >= :day_start AND deleted_at IS NULL LIMIT 1",
        {"k": key_name, "s": trigger_state, "day_start": day_start},
    )
    return row is not None


async def _execute_auto(key_name: str, new_value: str | None, proposal_id: int) -> bool:
    """自动档执行分流（一.19：执行必写 adaptation_log——executed=1 由调用方 UPDATE）。

    - 通知类 → tools.exec_notify_tool（站内通知，biz_ref 绑提案 id）；
    - policy 类 → tools.exec_policy_upsert（policy_rule 登记，读取路径 S4 承接）；
    - 未知键/确认档 → 不执行（返回 False，提案保持影子）。
    """
    tool_key = _AUTO_EXECUTORS.get(key_name)
    if tool_key is None:
        return False
    tool = tools.get_tool(tool_key)
    if tool is None or tool.autonomy != "auto":  # 放权护栏：非自动档永不执行
        raise ValueError(tools._FORBIDDEN_LABEL)
    if tool_key.startswith("notify_"):
        await tools.exec_notify_tool(tool_key, proposal_id)
    else:
        await tools.exec_policy_upsert(key_name, str(new_value or ""))
    return True


def _cst_week_label() -> str:
    iso = datetime.now(tz=ZoneInfo("Asia/Shanghai")).date().isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


async def _week_recheck_rule() -> tuple[str, str | None, str, int] | None:
    """S4-A 确认档提案规则：本周 checks_done=0 且有掌握点 → 复诊建议（须确认）。

    数据源 records.service（一.14）；快照态规则无命中时才评估（优先级最低）。
    """
    week = await records_service.get_record("week", _cst_week_label())
    if int(week["checks_done"]) == 0 and int(week["points_mastered"]) > 0:
        return ("action:recheck_confirm", None, "confirm", int(week["points_mastered"]))
    return None


async def _week_replan_rule() -> tuple[str, str | None, str, int, int] | None:
    """S6 确认档提案规则（replan_week · 选项 C）：周中完成率低 → 引导手动重排。

    信号：当周 checklist 项 ≥5、完成率 <30%、今天 ≥ 周四（执行体仅发引导通知，
    不自动改动计划——计划改动权保留在用户，选项 A/B 真重排留产品裁定）。
    """
    if datetime.now(tz=ZoneInfo("Asia/Shanghai")).weekday() < _REPLAN_MIN_WEEKDAY:
        return None
    prog = await plans_service.get_week_progress()
    if prog["total"] < _REPLAN_TOTAL_MIN:
        return None
    rate = prog["done"] / prog["total"]
    if rate >= _REPLAN_RATE_MAX:
        return None
    return ("action:replan_confirm", None, "confirm", int(prog["done"]), int(prog["total"]))


async def run_cycle() -> dict[str, Any]:
    """单循环：读学习者模型快照 → 规则提案 → 自动档同事务执行 / 确认档留待确认。"""
    snapshot = await learner_service.latest_state()
    if snapshot is None:
        return {"proposed": False, "session_state": None, "reason": "no_state"}
    trigger = _pick_state(snapshot)
    autonomy: str
    reason: str
    if trigger is not None:
        key_name, new_value, autonomy = _PROPOSAL_RULES[trigger]
        reason = _REASON_TEMPLATES[trigger].format(
            focus=snapshot["focus"],
            eng=snapshot["engagement"],
            fatigue=snapshot["fatigue"],
        )
    else:
        week_rule = await _week_recheck_rule()
        if week_rule is None:
            week_rule = await _week_replan_rule()  # 复诊信号无命中 → 重排信号
        if week_rule is None:
            return {
                "proposed": False,
                "session_state": snapshot["session_state"],
                "reason": "no_rule_hit",
            }
        if len(week_rule) == 4:  # 复诊：pm
            key_name, new_value, autonomy, pm = week_rule
            trigger = "normal"
            reason = _RECHECK_CONFIRM_REASON.format(pm=pm)
        else:  # 重排：done/total
            key_name, new_value, autonomy, done_n, total_n = week_rule
            trigger = "normal"
            reason = _REPLAN_CONFIRM_REASON.format(done=done_n, total=total_n)
    if await _has_today_dup(key_name, trigger):
        return {
            "proposed": False,
            "session_state": snapshot["session_state"],
            "reason": "deduped",
            "key_name": key_name,
        }
    executed = False
    async with db.tx():
        cur = await db.execute(
            "INSERT INTO adaptation_log (user_id, autonomy_level, key_name, old_value, "
            "new_value, reason, trigger_state, executed, created_at) VALUES "
            "(:user_id, :au, :k, NULL, :nv, :reason, :ts, 0, :now)",
            {
                "au": autonomy,
                "k": key_name,
                "nv": new_value,
                "reason": reason,
                "ts": trigger,
                "now": _utc_now(),
            },
        )
        proposal_id = int(cur.lastrowid)
        if autonomy == "auto" and await _execute_auto(key_name, new_value, proposal_id):
            await db.execute(
                "UPDATE adaptation_log SET executed = 1 WHERE id = :pid AND user_id = :user_id",
                {"pid": proposal_id},
            )
            executed = True
    return {
        "proposed": True,
        "session_state": snapshot["session_state"],
        "key_name": key_name,
        "new_value": new_value,
        "trigger_state": trigger,
        "autonomy": autonomy,
        "executed": executed,
    }
