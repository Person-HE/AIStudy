"""agent tools（S3 工具空间）：智能体工具注册表 + 三档自主权标注（一.19）。

- 工具登记面：key/label/autonomy 三档（auto=自动档可直调；confirm=确认档须用户
  确认；forbidden=禁止档永不可调——仅登记示意，无执行体）。
- S3 放权口径：**自动档工具可直调**（cycle 内提案即执行）；执行必写 adaptation_log
  （executed=1，一.19）；确认档提案保持 executed=0 待确认链（S4 承接）；禁止档
  在 run 分流层拒绝（raise → 不可达执行体）。
- 数据写口：通知走 core.notify.notify()（notification 表正式写路径）；B 轨调参
  登记走 policy_rule 表 upsert（S3 读取路径仍 constants——无行为变化，通路验证）。
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.config import constants as C
from app.core import db, notify

_ISO = "%Y-%m-%dT%H:%M:%SZ"


@dataclass(frozen=True)
class ToolDef:
    key: str
    label: str
    autonomy: str  # auto / confirm / forbidden
    note: str = ""


TOOLS: dict[str, ToolDef] = {
    # —— 自动档（一.19：陪伴/检测类，可直调；执行必写 adaptation_log）——
    "notify_companion": ToolDef(
        "notify_companion", "陪伴话术", "auto", "会话态受挫时发一条站内陪伴通知"
    ),
    "notify_break": ToolDef(
        "notify_break", "休息建议", "auto", "会话态疲劳时发一条站内休息通知"
    ),
    "seed_recheck_pool": ToolDef(
        "seed_recheck_pool", "复检池化", "auto", "检验未过的小点入 item_pool（检测类）"
    ),
    "adjust_policy_b": ToolDef(
        "adjust_policy_b", "B 轨调参", "auto", "B 轨键写入 policy_rule 登记（读取路径 S4 承接）"
    ),
    # —— 确认档（一.19：计划重排/复诊/删改任务须用户确认；S4 承接执行体）——
    "replan_week": ToolDef("replan_week", "计划重排", "confirm", "S4 承接：重排当周 checklist"),
    # —— 禁止档（一.19：永不可调；仅登记示意）——
    "wipe_data": ToolDef("wipe_data", "清空数据", "forbidden", "永不可调（一.19 禁止档示意位）"),
}

_FORBIDDEN_LABEL = "禁止档工具不可执行（一.19）"

# B 轨键单唯一登记面=config.constants.B_TRACK_KEYS（param-freeze 附录签字键单；
# A 轨键禁入 policy_rule——一.9 v2 双轨护栏 4：调节仅限自动档工具域且仅限 B 轨键）



def get_tool(key: str) -> ToolDef | None:
    return TOOLS.get(key)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


# --------------------------------------------------------------------------- #
# 自动档执行体（S3）：通知类 / B 轨登记类——均由 cycle 在事务内调用
# --------------------------------------------------------------------------- #

_NOTIFY_COPY: dict[str, tuple[str, str]] = {
    "notify_companion": (
        "别急，换个说法试试",
        "这个点有点绕，休息一下或换个小点，回来再看往往就顺了",
    ),
    "notify_break": (
        "歇一会儿吧",
        "学了挺久了，喝口水看看窗外，回来效率更高",
    ),
}


async def exec_notify_tool(key: str, proposal_id: int) -> int | None:
    """通知类自动档执行体：发一条站内通知（biz_ref 绑提案 id，24h 去重窗口生效）。"""
    tool = get_tool(key)
    if tool is None or tool.autonomy != "auto":
        raise ValueError(_FORBIDDEN_LABEL)
    title, body = _NOTIFY_COPY[key]
    return await notify.notify(
        "inapp", title, body, {"type": "agent", "id": int(proposal_id)}
    )


async def exec_policy_upsert(key_name: str, value: str) -> None:
    """B 轨调参登记：policy_rule upsert（单 user 单键 active 唯一；track='B'）。

    S3 口径：仅落登记行（值=现行 constants 默认），B 轨读取路径仍走 constants
    （param-freeze 附录 S0 修订 2 口径），S4 承接读取切换——无行为变化。
    非policy: 前缀键拒绝；A 轨键名在此层不识别（S4 读取切换时统一校验）。
    """
    if not key_name.startswith("policy:"):
        raise ValueError(f"非 policy 键不可入 policy_rule: {key_name}")
    rule_key = key_name[len("policy:") :]
    if rule_key not in C.B_TRACK_KEYS:  # A 轨键借道拒绝（一.9 v2 冻结面）
        raise ValueError(f"非 B 轨键不可入 policy_rule: {rule_key}")
    now = _utc_now()
    await db.execute(
        "INSERT INTO policy_rule (user_id, key, value, track, created_at) "
        "VALUES (:user_id, :k, :v, 'B', :now) "
        "ON CONFLICT (user_id, key) WHERE deleted_at IS NULL DO UPDATE SET "
        "value = excluded.value, updated_at = excluded.updated_at",
        {"k": rule_key, "v": value, "now": now},
    )


# --------------------------------------------------------------------------- #
# item_pool 承接（S3）：复检池化钩子——检域 complete 事务内触发（订阅方禁开 tx）
# --------------------------------------------------------------------------- #

_RECHECK_KIND = "quiz_recheck"


async def on_check_complete(payload: dict[str, Any]) -> None:
    """检完成钩子（S3 池化 + S4-C 出池）：复用调用方事务（core/hooks 契约禁开 tx）。

    - not_mastered → 入池（kind='quiz_recheck'，payload={lp_id} 引用形，零正文）
      + adaptation_log（tool:seed_recheck_pool，executed=1）；同 lp active 幂等跳过。
    - mastered → 出池（软删该 lp active 池项）+ adaptation_log（tool:drain_recheck_pool，
      executed=1）；无池项静默返回（零动作零写）。
    """
    result = payload.get("result")
    if result == "not_mastered":
        await _seed_recheck_pool(int(payload["lp_id"]))
    elif result == "mastered":
        await _drain_recheck_pool(int(payload["lp_id"]))


async def _seed_recheck_pool(lp_id: int) -> None:
    """入池面（S3）：active 池项存在即跳过 + 同事务落 adaptation_log。"""
    lp_tag = json.dumps([lp_id], ensure_ascii=False)  # '["12"]' 精确引用形
    dup = await db.q_one(
        "SELECT id FROM item_pool WHERE user_id = :user_id AND kind = :kind "
        "AND tags = :lp_tag AND deleted_at IS NULL LIMIT 1",
        {"kind": _RECHECK_KIND, "lp_tag": lp_tag},
    )
    if dup is not None:
        return
    now = _utc_now()
    await db.execute(
        "INSERT INTO item_pool (user_id, kind, payload, tags, created_at) "
        "VALUES (:user_id, :kind, :payload, :tags, :now)",
        {
            "kind": _RECHECK_KIND,
            "payload": json.dumps({"lp_id": lp_id}, ensure_ascii=False),
            "tags": lp_tag,
            "now": now,
        },
    )
    await db.execute(
        "INSERT INTO adaptation_log (user_id, autonomy_level, key_name, new_value, "
        "reason, trigger_state, executed, created_at) VALUES "
        "(:user_id, 'auto', 'tool:seed_recheck_pool', :nv, :reason, NULL, 1, :now)",
        {
            "nv": str(lp_id),
            "reason": f"检验未过（lp_id={lp_id}）→ 复检池化（检测类自动档，同判定事务落账）",
            "now": now,
        },
    )


async def _drain_recheck_pool(lp_id: int) -> None:
    """出池面（S4-C）：复检通过 → 软删 active 池项；有出池动作才记台账。"""
    lp_tag = json.dumps([lp_id], ensure_ascii=False)
    cur = await db.execute(
        "UPDATE item_pool SET deleted_at = :now WHERE user_id = :user_id AND kind = :kind "
        "AND tags = :lp_tag AND deleted_at IS NULL",
        {"kind": _RECHECK_KIND, "lp_tag": lp_tag, "now": _utc_now()},
    )
    if cur.rowcount == 0:
        return
    await db.execute(
        "INSERT INTO adaptation_log (user_id, autonomy_level, key_name, new_value, "
        "reason, trigger_state, executed, created_at) VALUES "
        "(:user_id, 'auto', 'tool:drain_recheck_pool', :nv, :reason, NULL, 1, :now)",
        {
            "nv": str(lp_id),
            "reason": f"复检通过（lp_id={lp_id}）→ 复检池出池（检测类自动档，同判定事务落账）",
            "now": _utc_now(),
        },
    )


# 模块导入期注册（main.py 导入 tools 即订阅；同 records 先例）。
from app.core import hooks  # noqa: E402

hooks.register_check_complete(on_check_complete)
