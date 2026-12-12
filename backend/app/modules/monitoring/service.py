"""monitoring service（T-082）：POST /monitoring/focus 失焦分级决策（决策点⑧）。

规则映射（08-monitoring-domain.md T-082；ops §2 冻结值、flows §9.1、契约 §9）：
- rule 1：body=trigger(idle|switch_tab)/duration_ms/page_path（B19）；422 #1 由 schema 管网承担。
- rule 2：决策点⑧——ai_core purpose=monitor（schema=MonitorOut，输入=trigger/duration_ms+
  当日进度+历史 intervention_log），供强介入分支 popup|minigame 二选一。本地护栏优先：
  冷却内/日上限外→直接 action=none（不调 AI）。
- rule 3 分级（ops §2）：
  a. idle 且 IDLE_MS(3min) ≤ duration_ms < STRONG_MS(5min) → action=hint（文案组取自常量表，
     轮换下发；hint 冷却 HINT_COOLDOWN_MS=10min，同冷却内→none+cooldown_remaining_ms）。
     「冷却内不调 AI」（护栏先行，断言 transport.calls=0）。
  b. idle 且 duration_ms ≥ STRONG_MS（=_STRONG_MS 冻结 5min——R1-B8 口径：3min 自造分支
     已删，strong 内不含 hint 分段）或 trigger=switch_tab（立即强介入，duration 不设门槛）
     → action=popup|minigame（AI 二选一）；strong 冷却 STRONG_COOLDOWN_MS=30min、当日
     ≤ STRONG_MAX_PER_DAY=4 次 → 超出→none。
- rule 4：响应 {action, reason, cooldown_remaining_ms:int, intervention_id?:int, game?:…}；
  action=popup|minigame 时服务端建 intervention_log 并返回 intervention_id（B27③）；
  none/hint 不建 log、省略该字段（hint 文案经 reason 下发——T-085 toast 消费常量组文案）。
- rule 5：answer_index 允许下发；正确性由前端比对经 §9 intervention 回执 meta.correct 上报。
- rule 6：intervention_log 字段=trigger/threshold_applied(=duration_ms)/action/ai_decision
  JSON/resolved=0；回执闭环 resolved=1 由 T-081 events 承接。
- rule 7 红线（v2 · S0 修订 1 · 2026-12-03 签字）：不读 lesson/kdoc/kp 正文（不变）；
  可读学习者模型聚合状态向量（知识掌握概率/认知状态/画像标签——数值或短标签，无正文）；
  可写适配域 5 新表（state_snapshot / adaptation_log / learner_profile / policy_rule /
  item_pool）；**仍禁写现有学习态原表**（learning_point / plan / check_session /
  learning_record 等——状态机 9 边与事务一致性不受冲击）。
  L2 监测输入面维持原口径：当日 learning_record 汇总行 + intervention_log 历史。
- R1-B8 降级：AI 失败（AI_UNAVAILABLE#21 / AI_TIMEOUT#22 / AI_OUTPUT_INVALID#23）→ 按本地
  阈值执行 popup（记 #21 落 ai_call_log——llm 层已记账）+ 本地文案；AI 对 minigame 漏发
  game 同按失败降级 popup。
- hint 冷却锚点为进程内存（v1 单机单用户同 ai_core 熔断口径；重启丢一次 hint 冷却属可
  接受退化，护栏上限 10min）。测试入口 reset_focus_state() 复位（同 reset_circuit 先例）。
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import constants as C
from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.monitoring.schema import FocusIn, MonitorOut
from app.modules.agent import service as agent_service  # S4-B：B 轨运行期读口（一.14 走 service）

_ISO = "%Y-%m-%dT%H:%M:%SZ"

# AI 失败码集合：降级白名单（R1-B8：AI 失败→本地阈值执行 popup；#21 已由 llm 层记账）。
_AI_DEGRADE_CODES = frozenset(
    {
        ErrorCode.AI_UNAVAILABLE.name,
        ErrorCode.AI_TIMEOUT.name,
        ErrorCode.AI_OUTPUT_INVALID.name,
    }
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


# --------------------------------------------------------------------------- #
# hint 冷却状态（进程内存；v1 单机单用户）
# --------------------------------------------------------------------------- #
_hint_since_mono: float = -1e12
_hint_served: int = 0


def reset_focus_state() -> None:
    """测试入口：复位 hint 冷却/轮换状态（先例：ai_core.reset_circuit）。"""
    global _hint_since_mono, _hint_served
    _hint_since_mono = -1e12
    _hint_served = 0


# --------------------------------------------------------------------------- #
# L2 AI 输入装配（rule 2：当日进度 + 历史 intervention_log；无学习数据正文）
# --------------------------------------------------------------------------- #


async def _today_progress_line() -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    row = await db.q_one(
        "SELECT study_minutes, points_mastered, checks_done, check_pass_rate "
        "FROM learning_record WHERE user_id = :user_id AND period_type = 'day' "
        "AND period_value = :d AND deleted_at IS NULL",
        {"d": today},
    )
    if row is None:
        return "当日进度：今日尚无学习记录行（study_minutes=0）"
    return (
        f"当日进度：今日 study_minutes={row['study_minutes']} "
        f"points_mastered={row['points_mastered']} checks_done={row['checks_done']} "
        f"check_pass_rate={row['check_pass_rate']}"
    )


async def _history_lines() -> str:
    rows = await db.q(
        "SELECT trigger, action, resolved, created_at FROM intervention_log "
        "WHERE user_id = :user_id AND deleted_at IS NULL "
        "ORDER BY id DESC LIMIT 5",
        {},
    )
    if not rows:
        return "历史 intervention_log：无"
    items = "；".join(
        f"{r['trigger']}/{r['action']}/resolved={r['resolved']}/{r['created_at']}" for r in rows
    )
    return f"历史 intervention_log（最近{len(rows)}条）：{items}"


async def _monitor_content(body: FocusIn) -> str:
    prog = await _today_progress_line()
    hist = await _history_lines()
    return (
        f"失焦信号：trigger={body.trigger} duration_ms={body.duration_ms} "
        f"page_path={body.page_path}\n{prog}\n{hist}\n"
        "请给出强介入方式二选一（popup=仅弹窗 / minigame=弹窗+知识化微游戏）：若判定拉回"
        "效果好选 minigame 并出 1 题知识化微游戏（answer_index 为正确选项下标）。"
    )


# --------------------------------------------------------------------------- #
# L2 护栏查询（rule 3b：strong 冷却 30min + 当日 ≤4 次）
# --------------------------------------------------------------------------- #


async def _last_strong_log() -> Any:
    return await db.q_one(
        "SELECT created_at FROM intervention_log WHERE user_id = :user_id "
        "AND action IN ('popup', 'minigame') AND deleted_at IS NULL "
        "ORDER BY created_at DESC LIMIT 1",
        {},
    )


def _remaining_ms(last_created: str | None, cooldown_ms: int) -> int:
    """last strong 起算的强介入冷却剩余（S5-B：冷却时长经 B 轨读值传入）。"""
    if not last_created:
        return 0
    try:
        created = datetime.strptime(last_created, _ISO).replace(tzinfo=timezone.utc)
    except ValueError:
        return 0
    elapsed_ms = (datetime.now(timezone.utc) - created).total_seconds() * 1000
    return int(max(0, cooldown_ms - elapsed_ms))


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #


async def evaluate_focus(body: FocusIn) -> dict[str, Any]:
    """rule 1~5 全量落位。"""
    global _hint_served, _hint_since_mono

    # ---- L0：未达任何阈值（idle <3min）→ none（不调 AI、不建 log） ----
    # S5-B：分级三键 B 轨运行期读值（policy_rule 有登记用之，否则 constants 默认）
    idle_ms = await agent_service.read_policy_int("IDLE_MS", C.IDLE_MS)
    if body.trigger == "idle" and body.duration_ms < idle_ms:
        return {"action": "none", "reason": "below_threshold", "cooldown_remaining_ms": 0}

    # ---- L1：hint 分支（idle 3~5min；本地分级，无 AI） ----
    # S4-B：B 轨 HINT_COOLDOWN_MS 运行期读值（policy_rule 有登记用之，否则 constants）
    strong_ms = await agent_service.read_policy_int("STRONG_MS", C.STRONG_MS)
    hint_cooldown = await agent_service.read_policy_int("HINT_COOLDOWN_MS", C.HINT_COOLDOWN_MS)
    if body.trigger == "idle" and body.duration_ms < strong_ms:
        remaining_hint = int(
            hint_cooldown - (time.monotonic() - _hint_since_mono) * 1000
        )
        if remaining_hint > 0:  # 同冷却内 → none + 剩余（不调 AI）
            return {
                "action": "none",
                "reason": "hint_cooldown",
                "cooldown_remaining_ms": remaining_hint,
            }
        _hint_since_mono = time.monotonic()
        _hint_served += 1
        return {
            "action": "hint",
            "reason": C.HINT_TEXTS[(_hint_served - 1) % len(C.HINT_TEXTS)],
            "cooldown_remaining_ms": hint_cooldown,
        }

    # ---- L2：idle ≥5min 或 switch_tab（立即）→ 强介入 ----
    # 护栏先行（rule 2：冷却内/日上限外 → none，不调 AI）
    strong_cooldown = await agent_service.read_policy_int(
        "STRONG_COOLDOWN_MS", C.STRONG_COOLDOWN_MS
    )
    last = await _last_strong_log()
    strong_remaining = _remaining_ms(last["created_at"] if last else None, strong_cooldown)
    if strong_remaining > 0:
        return {
            "action": "none",
            "reason": "strong_cooldown",
            "cooldown_remaining_ms": strong_remaining,
        }
    day_start = (
        datetime.now(timezone.utc).strftime("%Y-%m-%d") + "T00:00:00Z"
    )
    count = await db.scalar(
        "SELECT COUNT(*) FROM intervention_log WHERE user_id = :user_id "
        "AND action IN ('popup', 'minigame') AND deleted_at IS NULL "
        "AND created_at >= :day_start",
        {"day_start": day_start},
    )
    if count >= C.STRONG_MAX_PER_DAY:
        return {
            "action": "none",
            "reason": "strong_day_limit",
            "cooldown_remaining_ms": strong_remaining,
        }

    # 决策点⑧：ai_core purpose=monitor（schema 校验强制；二选一 + minigame 出题）
    content = await _monitor_content(body)
    degraded = False
    game_out: dict[str, Any] | None = None
    reason: str
    try:
        resp = await call_llm(
            Purpose.MONITOR, [{"role": "user", "content": content}], schema=MonitorOut
        )
        ai: MonitorOut = resp.parsed  # type: ignore[assignment]
        reason = ai.reason
        if ai.action == "popup":
            action = "popup"
        elif ai.game is not None:
            action = "minigame"
            game_out = {
                "game_type": ai.game.game_type,
                "payload": {
                    "question": ai.game.payload.question,
                    "options": ai.game.payload.options,
                    "answer_index": ai.game.payload.answer_index,
                },
            }
        else:  # AI 选 minigame 但漏发 game → 同失约？降级（输出不完整即失败）
            degraded = True
            action = "popup"
            reason = C.STRONG_DEGRADE_REASON
    except AppError as exc:
        if exc.code.name not in _AI_DEGRADE_CODES:
            raise
        degraded = True  # R1-B8：AI 失败 → 按本地阈值执行 popup（#21 已由 llm 层记账）
        action = "popup"
        reason = C.STRONG_DEGRADE_REASON

    # rule 4/6：intervention_log 落痕（INSERT...RETURNING 走 q_one）
    row = await db.q_one(
        "INSERT INTO intervention_log (user_id, trigger, threshold_applied, action, "
        "ai_decision, resolved, created_at) "
        "VALUES (:user_id, :trigger, :thr, :action, :ai, 0, :now) RETURNING id",
        {
            "trigger": body.trigger,
            "thr": body.duration_ms,
            "action": action,
            "ai": json.dumps(
                {
                    "action": action,
                    "reason": reason,
                    "degraded": degraded,
                    "game_type": game_out["game_type"] if game_out else None,
                    "trigger": body.trigger,
                    "duration_ms": body.duration_ms,
                },
                ensure_ascii=False,
            ),
            "now": _utc_now(),
        },
    )
    out: dict[str, Any] = {
        "action": action,
        "reason": reason,
        "cooldown_remaining_ms": C.STRONG_COOLDOWN_MS,
        "intervention_id": int(row["id"]),
    }
    if game_out is not None:
        out["game"] = game_out
    return out
