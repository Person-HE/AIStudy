"""POST /reviews/{id}/complete（T-073）：复习完成 + AI 微调（决策点⑦'）。

规则映射（07-review-domain.md T-073）：
- rule 1：契约 §8 体 {self_report?:str(0..500)}（422 #1 由 schema.py Body 管网）；
  200 {result, mastery, lp_status, next:{review_task_id, due_at}}（next 恒非空：
  kept=档位后移新任务；decayed=回退密集新任务——rule 2b/2c）。
- rule 2：AI 判（Purpose.RETUNE，schema {result,ai_adjust,mastery}），无本地降级——
  AI 挂（#21/#22）直接上抛=任务保持 pending 可重试；AI 只输出系数不越域
  （clamp 0.5~2.0 / 0..1 在本层实现，rule 2 决策点行）。
- rule 3：tx 内——review_task.result=kept|decayed + ai_adjust + status=done +
  completed_at；lp.mastery 更新（decayed 即下调）；调 on_review_complete
  （T-071：建下一档/回密集、kept 边迁移需复习→已掌握）。tx 外——kept 时
  grant_review_keep_exp（exp+=2，成长 tx 与本 tx 分离；失败仅日志不连坐，
  T-062 rule 4 口径；review_keep_20 徽章在 apply_exp 内经 _profile_counts 判定）。
- rule 5：重复 complete → 409 #33；rule 6：不存在→404 #32（均先于 AI 调用，
  免白烧 AI 配额）。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel

from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.config import constants as C
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.jobs.tasks.review_schedule import on_review_complete
from app.modules.achievement.service import grant_review_keep_exp

_ISO = "%Y-%m-%dT%H:%M:%SZ"


class RetuneOut(BaseModel):
    """rule 2 指定 schema：字段名逐字对齐 prompt 输出协议，防漂移。"""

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


async def _task_with_lp(review_task_id: int) -> dict[str, Any]:
    """任务行 + lp 摘要 + mastery + 历史信号（rule 2 输入=mastery+历史信号+self_report）。

    数据落位：mastery/est 取 lp；历史=该 lp 最近一条 check_session 的 result 与
    judge_signals + 该 lp 已完成 review 历史计数（kept/decayed 计）。
    """
    row = await db.q_one(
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
        "WHERE t.id = :rid AND t.user_id = :user_id AND t.deleted_at IS NULL",
        {"rid": review_task_id},
    )
    if row is None:
        raise AppError(ErrorCode.REVIEW_TASK_NOT_FOUND, details={"review_task_id": review_task_id})  # #32
    return row


def _retune_payload(row: dict[str, Any], self_report: Optional[str]) -> str:
    """rule 2 AI 输入：mastery + 历史信号 + self_report（业务字段平铺，USER_DATA 由 call_llm 包裹）。"""
    review_no = int(row["review_history_count"] or 0) + 1
    hyp = {"kp_title": row["kp_title"], "kp_summary": row["kp_summary"]}
    return (
        "具体任务：复习微调判定\n"
        f"复习序号：第 {review_no} 次复习\n"
        f"小点标题：{row['lp_title']}\n"
        f"所属知识点：{hyp['kp_title']}\n"
        f"要点摘要：{hyp['kp_summary'] or '（无）'}\n"
        f"计划学习时长：{row['lp_est']} 分钟\n"
        f"当前掌握度（mastery）：{float(row['lp_mastery'] or 0):.2f}\n"
        f"上次检验结果：{row['last_check_result'] or '无'}\n"
        f"上次检验信号（judge_signals）：{_fmt_signals(row['last_judge_signals'])}\n"
        f"\n自我评价（self_report）：\n{(self_report or '').strip() or '（无）'}\n"
    )


async def complete_review(review_task_id: int, self_report: Optional[str] = None) -> dict[str, Any]:
    """rule 1~6 全量落位；AI 挂为 #21 且任务保持 pending（无降级、可重试）。"""
    row = await _task_with_lp(review_task_id)
    if row["status"] == "done":  # rule 5（重复提交；先于 AI 调用）
        raise AppError(ErrorCode.REVIEW_TASK_ALREADY_DONE, details={"review_task_id": review_task_id})  # #33

    prompt = _retune_payload(row, self_report)
    resp = await call_llm(
        Purpose.RETUNE, [{"role": "user", "content": prompt}], schema=RetuneOut
    )
    retune: RetuneOut = resp.parsed  # type: ignore[assignment]
    result = retune.result
    ai_adjust = _clamp(retune.ai_adjust, C.AI_ADJUST_MIN, C.AI_ADJUST_MAX)  # AI 只输出系数不越域
    mastery = _clamp(retune.mastery, 0.0, 1.0)
    now = _utc_now()

    lp_status = "已掌握" if result == "kept" else "需复习"
    async with db.tx():
        cur = await db.execute(
            "UPDATE review_task SET result = :r, ai_adjust = :adj, status = 'done', "
            "completed_at = :now WHERE id = :rid AND user_id = :user_id AND status = 'pending'",
            {"r": result, "adj": ai_adjust, "now": now, "rid": review_task_id},
        )
        if cur.rowcount != 1:  # 并发窗口：恰被另一 complete 收口
            raise AppError(ErrorCode.REVIEW_TASK_ALREADY_DONE, details={"review_task_id": review_task_id})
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

    # T-062 rule 4：kept exp 账分离跟随 POST（exp 失败仅日志不连坐；review_keep_20 在 apply_exp 判定）
    if result == "kept":
        await grant_review_keep_exp({"lp_id": int(row["lp_id"]), "review_task_id": review_task_id})

    return {
        "review_task_id": review_task_id,
        "result": result,
        "mastery": mastery,
        "lp_status": lp_status,
        "next": {"review_task_id": nxt["review_task_id"], "due_at": nxt["due_at"]},
    }
