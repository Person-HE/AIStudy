"""复习结转（T-073 v2 · 检验式校验）：复习=对该点的检验判定，不再自述一句话。

- 交互面（2026-12-04 改造）：回访台任务 → 用户对该 lp 发起检验（check 域）→
  判定 mastered/not_mastered 经 core.hooks.check_complete 进入本域钩子
  settle_from_check → 结转 kept/decayed（同事务：review_task done + mastery +
  on_review_complete 下档）→ 任务自动完成。POST /reviews/{id}/complete 自述
  端点已移除（契约 §8 变更，副作用登记 interaction-spec §5）。
- rule 2（RETUNE）：AI 仍用于 mastery/系数微调（输入=本次检验判定摘要代替
  self_report——检验信号比自述更硬）；AI 挂（#21/#22）→ 本地降级结转
  （result=检验判定、mastery 沿用现值、ai_adjust=1.0，llm 层已记账）——
  用户已完成检验，不因 AI 故障滞留 pending（原口径修订）。
- rule 3：tx 内 review_task.result/ai_adjust/status=done/completed_at +
  lp.mastery + on_review_complete 下档；tx 外 kept 时 grant_review_keep_exp
  （失败仅日志不连坐，T-062 rule 4 口径）。
- rule 5：并发闸 UPDATE WHERE status='pending' rowcount=1（#33——钩子内静默，
  不外溢检验请求）；任务不存在 → #32 由 GET /reviews/{id} 读口承接。
- clamp 口径不变（rev-clamp-tested）：ai_adjust∈[AI_ADJUST_MIN,MAX]、mastery∈[0,1]。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel

from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.config import constants as C
from app.core import db, hooks
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs.tasks.review_schedule import on_review_complete
from app.modules.achievement.service import grant_review_keep_exp

_ISO = "%Y-%m-%dT%H:%M:%SZ"


class RetuneOut(BaseModel):
    """rule 2 指定 schema：字段名逐字对齐 prompt 输出协议，防漂移。

    检验式口径：result 仅作 AI 参考输出（真值=检验判定），AI 挂时降级不读它。
    """

    result: Literal["kept", "decayed"]
    ai_adjust: float
    mastery: float


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _fmt_signals(raw: Optional[str]) -> str:
    if not raw:
        return "无"
    return raw


async def _latest_check_summary(lp_id: int) -> str:
    """该 lp 最近一次检验的判定摘要（result + judge_signals，供 RETUNE 输入）。"""
    row = await db.q_one(
        "SELECT result, judge_signals FROM check_session WHERE user_id = :user_id "
        "AND lp_id = :lp AND deleted_at IS NULL ORDER BY id DESC LIMIT 1",
        {"lp": lp_id},
    )
    if row is None:
        return "（无）"
    return f"检验结果={row['result']}；判定信号={_fmt_signals(row['judge_signals'])}"


def _retune_payload(row: dict[str, Any], check_summary: str) -> str:
    """rule 2 AI 输入：mastery + 历史信号 + 本次检验判定摘要（代替 self_report）。

    业务字段平铺，USER_DATA 由 call_llm 包裹；judge_signals 属判定输出（非用户
    原文），wrap 层仍统一包裹（kn-llm-wrap 一致面）。
    """
    review_no = int(row["review_history_count"] or 0) + 1
    hyp = {"kp_title": row["kp_title"], "kp_summary": row["kp_summary"]}
    return (
        "具体任务：复习微调判定（检验式复习：本次复习通过一次检验完成）\n"
        f"复习序号：第 {review_no} 次复习\n"
        f"小点标题：{row['lp_title']}\n"
        f"所属知识点：{hyp['kp_title']}\n"
        f"要点摘要：{hyp['kp_summary'] or '（无）'}\n"
        f"计划学习时长：{row['lp_est']} 分钟\n"
        f"当前掌握度（mastery）：{float(row['lp_mastery'] or 0):.2f}\n"
        f"上次检验结果：{row['last_check_result'] or '无'}\n"
        f"上次检验信号（judge_signals）：{_fmt_signals(row['last_judge_signals'])}\n"
        f"\n本次检验判定摘要（review_check_summary）：\n{check_summary or '（无）'}\n"
    )


_TASK_SELECT = (
    "SELECT t.id AS rid, t.lp_id, t.due_at, t.baseline_interval, t.ai_adjust "
    "AS task_adjust, t.status, t.result, "
    "lp.title AS lp_title, lp.mastery AS lp_mastery, lp.est_minutes AS lp_est, "
    "kp.title AS kp_title, kp.summary AS kp_summary, "
    "(SELECT result FROM check_session cs WHERE cs.user_id = :user_id AND cs.lp_id = t.lp_id "
    "AND cs.deleted_at IS NULL ORDER BY cs.id DESC LIMIT 1) AS last_check_result, "
    "(SELECT judge_signals FROM check_session cs WHERE cs.user_id = :user_id AND cs.lp_id = t.lp_id "
    "AND cs.deleted_at IS NULL ORDER BY cs.id DESC LIMIT 1) AS last_judge_signals, "
    "(SELECT COUNT(*) FROM review_task rh WHERE rh.user_id = :user_id AND rh.lp_id = t.lp_id "
    "AND rh.status = 'done' AND rh.deleted_at IS NULL) AS review_history_count "
    "FROM review_task t "
    "JOIN learning_point lp ON lp.id = t.lp_id AND lp.deleted_at IS NULL "
    "JOIN knowledge_point kp ON kp.id = lp.kp_id AND kp.deleted_at IS NULL "
)


async def settle_review(row: dict[str, Any], check_result: str) -> dict[str, Any]:
    """检验式结转核心：check_result（mastered/not_mastered）→ kept/decayed 全落位。

    - result 映射：mastered→kept；not_mastered→decayed（真值来自检验判定，AI 不改判）；
    - RETUNE 仍跑（输入=本次检验判定摘要）：AI 输出 mastery/ai_adjust 微调值；
      AI 挂（#21/#22）→ 本地降级（mastery 沿用现值、ai_adjust=1.0，不滞留任务）；
    - tx：review_task done（#33 并发闸）+ lp.mastery + on_review_complete 下档；
    - tx 外：kept 时经验（失败仅日志）。
    """
    result = "kept" if check_result == "mastered" else "decayed"
    try:
        prompt = _retune_payload(row, await _latest_check_summary(int(row["lp_id"])))
        resp = await call_llm(
            Purpose.RETUNE, [{"role": "user", "content": prompt}], schema=RetuneOut
        )
        retune: RetuneOut = resp.parsed  # type: ignore[assignment]
        ai_adjust = _clamp(retune.ai_adjust, C.AI_ADJUST_MIN, C.AI_ADJUST_MAX)
        mastery = _clamp(retune.mastery, 0.0, 1.0)
    except AppError:
        # 检验式降级（原口径修订）：检验已完成，AI 故障不滞留任务——本地结转
        ai_adjust = 1.0
        mastery = _clamp(float(row["lp_mastery"] or 0), 0.0, 1.0)
    now = _utc_now()

    lp_status = "已掌握" if result == "kept" else "需复习"
    async with db.tx():
        cur = await db.execute(
            "UPDATE review_task SET result = :r, ai_adjust = :adj, status = 'done', "
            "completed_at = :now WHERE id = :rid AND user_id = :user_id AND status = 'pending'",
            {"r": result, "adj": ai_adjust, "now": now, "rid": int(row["rid"])},
        )
        if cur.rowcount != 1:  # 并发窗口：恰被另一结转收口（#33）
            raise AppError(
                ErrorCode.REVIEW_TASK_ALREADY_DONE, details={"review_task_id": int(row["rid"])}
            )
        await db.execute(
            "UPDATE learning_point SET mastery = :m, updated_at = :now "
            "WHERE id = :lp AND user_id = :user_id",
            {"m": mastery, "now": now, "lp": int(row["lp_id"])},
        )
        # T-071 rule 2：建下一档（kept 后移/decayed 回退）+ kept 边迁移（同事务）
        nxt = await on_review_complete(
            {"lp_id": int(row["lp_id"]), "baseline_interval": str(row["baseline_interval"])},
            result,
            ai_adjust,
        )

    # T-062 rule 4：kept exp 账分离（失败仅日志不连坐；review_keep_20 在 apply_exp 判定）
    if result == "kept":
        await grant_review_keep_exp({"lp_id": int(row["lp_id"]), "review_task_id": int(row["rid"])})

    return {
        "review_task_id": int(row["rid"]),
        "result": result,
        "mastery": mastery,
        "lp_status": lp_status,
        "next": {"review_task_id": nxt["review_task_id"], "due_at": nxt["due_at"]},
    }


async def settle_from_check(payload: dict[str, Any]) -> None:
    """检完成钩子入口（检验式复习 · 2026-12-04）：检验判定 → 自动结转待复习任务。

    - 选取该 lp 最早 due 的 pending 任务（凡 pending 即可结转：提前检验=记忆巩固，
      间隔语义由 on_review_complete 下档承担；overdue 亦在此面覆盖——rev-overdue-
      completable：逾期任务经检验同样可完成）；
    - 无 pending 任务 → 静默返回（检验不为复习而存在）；
    - 结转自管 tx（检完成调用方事务之外）：判定主事务先落定，复习结转独立成败；
    - #33 并发静默（钩子内不得外溢异常到检验请求）。
    """
    if payload.get("result") not in ("mastered", "not_mastered"):
        return
    lp_id = int(payload["lp_id"])
    row = await db.q_one(
        _TASK_SELECT
        + "WHERE t.lp_id = :lp AND t.status = 'pending' AND t.deleted_at IS NULL "
        "ORDER BY t.due_at ASC LIMIT 1",
        {"lp": lp_id},
    )
    if row is None:  # 无待复习任务：检验不为复习而存在（静默）
        return
    try:
        await settle_review(row, str(payload["result"]))
    except AppError as exc:  # 并发收口窗口（#33）：任务已被本钩子另一路结转
        if exc.code is not ErrorCode.REVIEW_TASK_ALREADY_DONE:
            raise


# 模块导入期注册（main.py 导入 review router → complete 即订阅；同 records/tools 先例）。
hooks.register_check_complete(settle_from_check)
