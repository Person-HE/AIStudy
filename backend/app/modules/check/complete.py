"""check complete（T-054 判定与状态迁移事务；契约 §6、flows §6.2、domain-model §2、B12）。

映射表（05-checking-domain.md T-054 业务规则→实现位置）：
- 规则 1：POST /checks/{check_id}/complete body {final_answer?}——对话类终局补充，
  以 user 行入 transcript（ai_conversation ref_type='check'）。
- 规则 2a：拉全量 transcript（对话按 ai_conversation 行序、客观题按 check_session.
  transcript JSON）→ ai_core purpose=judge 结构化输出（schema=JudgeResult 必须——
  constitution 二.3）：{result, judge_signals{四字段}, judge_summary}（B12；无
  suggested_status/missed_kps/evidence/confidence 旧结构）。
- 规则 2b：tx 内落 judge_signals（四字段 JSON——consistency/recall_completeness 取
  AI 值，turns=对话轮数+客观题作答题数、latency_ms=AI 判定调用实测耗时）+
  judge_summary + result + status=finished + finished_at。
- 规则 2c：mastered→update_lp_status(lp,'已掌握')（状态机边 ⑥）+ emit_check_mastered
  钩子（T-071 复习排期/T-061 记录/checklist 级联，各订阅方幂等）；not_mastered→
  update_lp_status(lp,'未学')（边 ④，AC-009-2 回流，不入复习队列）。
- 规则 2d：R2 无依据守卫——judge_signals 缺信号→重试 1 次→仍缺→500
  JUDGE_SIGNAL_MISSING #28（不写 result、不迁移）。
- 规则 2e：AI 输出不合 schema→call_llm 内建重试 1 次→仍失败 502 #23 不落判定
  （session 保持 running 可重 complete）。
- 规则 3：响应 {check_id, result, judge_signals, judge_summary, lp_status}。
- 规则 4：session 已 finished→返回已有 result（200，不重放迁移/钩子）。
- 规则 5：GET /checks/{check_id}——查询面；不存在→404 #26。
"""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.ai_core.llm import call_llm
from app.ai_core.schemas import Purpose
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.core.hooks import emit_check_complete, emit_check_mastered
from app.modules.achievement.service import grant_mastered_exp
from app.core.status_machine import update_lp_status
from app.modules.check.schema import JudgeResult, JudgeSignals

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


async def _session_with_lp(check_id: int) -> dict[str, Any]:
    row = await db.q_one(
        "SELECT cs.id, cs.lp_id, cs.mode, cs.mode_source, cs.status, cs.result, "
        "cs.judge_signals, cs.judge_summary, cs.started_at, cs.finished_at, cs.transcript, "
        "lp.status AS lp_status, lp.title AS lp_title, kp.title AS kp_title, kp.summary "
        "FROM check_session cs "
        "JOIN learning_point lp ON lp.id = cs.lp_id "
        "JOIN knowledge_point kp ON kp.id = lp.kp_id "
        "WHERE cs.id = :cid AND cs.user_id = :user_id AND cs.deleted_at IS NULL",
        {"cid": check_id},
    )
    if row is None:
        raise AppError(ErrorCode.CHECK_NOT_FOUND, details={"check_id": check_id})  # #26
    return dict(row)


def _parse_rolling(raw: Optional[str]) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except json.JSONDecodeError:  # pragma: no cover - 落库由本域生成
        return {}


async def _transcript_text(check_id: int, row: dict[str, Any]) -> str:
    """全量 transcript：对话按 ai_conversation 行序 + 客观题按 session.transcript JSON。"""
    conv_rows = await db.q(
        "SELECT role, content FROM ai_conversation "
        "WHERE ref_type = 'check' AND ref_id = :cid AND user_id = :user_id "
        "AND deleted_at IS NULL ORDER BY id",
        {"cid": check_id},
    )
    parts = [f"[{'user' if r['role'] == 'user' else 'ai'}] {r['content']}" for r in conv_rows]
    if row["transcript"]:
        try:
            for e in json.loads(row["transcript"]) or []:
                parts.append(
                    f"[answer] qid={e.get('qid')} 选={e.get('answer_index')} "
                    f"对错={'对' if e.get('correct') else '错'}"
                )
        except json.JSONDecodeError:  # pragma: no cover
            pass
    return "\n".join(parts)


def _judge_payload(row: dict[str, Any], transcript: str, turns: int) -> str:
    return (
        "具体任务：终局判定\n"
        f"小点标题：{row['lp_title']}\n"
        f"要点摘要：{row['summary'] or '（无）'}\n"
        f"检验轮数（服务端统计）：{turns}\n"
        f"\n检验对话与作答记录（transcript）：\n{transcript}\n"
    )


def _finished_body(row: dict[str, Any]) -> dict[str, Any]:
    """规则 4：已 finished 幂等回放（不重放迁移/钩子）。"""
    try:
        signals = json.loads(row["judge_signals"]) if row["judge_signals"] else None
    except json.JSONDecodeError:  # pragma: no cover
        signals = None
    return {
        "check_id": row["id"],
        "result": row["result"],
        "judge_signals": signals,
        "judge_summary": row["judge_summary"],
        "lp_status": row["lp_status"],
    }


async def complete_check(check_id: int, final_answer: Optional[str]) -> dict[str, Any]:
    """规则 1~4；决策点⑥唯一状态判定点（result/status/迁移全部在 tx 内收口）。"""
    row = await _session_with_lp(check_id)
    if row["status"] == "aborted":
        raise AppError(ErrorCode.CHECK_ABORTED, details={"check_id": check_id})  # #27
    if row["status"] == "finished":
        return _finished_body(row)  # 规则 4 幂等

    # 规则 1：对话类终局补充 → user 行入 transcript（每次终局补充都留痕）
    if final_answer and final_answer.strip():
        await db.execute(
            "INSERT INTO ai_conversation "
            "(user_id, session_id, ref_type, ref_id, role, content, created_at) "
            "VALUES (:user_id, :sid, 'check', :ref, 'user', :content, :now)",
            {"sid": uuid.uuid4().hex, "ref": check_id, "content": final_answer,
             "now": _utc_now()},
        )

    rolling = _parse_rolling(row["judge_signals"])
    transcript_entries = 0
    if row["transcript"]:
        try:
            entries = json.loads(row["transcript"])
            transcript_entries = len(entries) if isinstance(entries, list) else 0
        except json.JSONDecodeError:  # pragma: no cover
            transcript_entries = 0
    turns = int(rolling.get("turns", 0)) + transcript_entries  # 聚合（rule 2b）

    transcript = await _transcript_text(check_id, row)
    prompt = _judge_payload(row, transcript, turns)

    start = time.perf_counter()
    resp = await call_llm(
        Purpose.JUDGE, [{"role": "user", "content": prompt}], schema=JudgeResult
    )
    latency_ms = int((time.perf_counter() - start) * 1000)

    judge: JudgeResult = resp.parsed  # type: ignore[assignment]
    # 规则 2d：R2 无依据守卫——缺一致性/召回信号 → 重试 1 次 → 仍缺 → #28
    if judge.judge_signals.consistency is None or judge.judge_signals.recall_completeness is None:
        resp = await call_llm(
            Purpose.JUDGE, [{"role": "user", "content": prompt}], schema=JudgeResult
        )
        latency_ms = int((time.perf_counter() - start) * 1000)
        judge = resp.parsed  # type: ignore[assignment]
        if judge.judge_signals.consistency is None or judge.judge_signals.recall_completeness is None:
            raise AppError(ErrorCode.JUDGE_SIGNAL_MISSING, details={"check_id": check_id})

    signals = JudgeSignals(
        consistency=judge.judge_signals.consistency,  # type: ignore[arg-type]
        recall_completeness=judge.judge_signals.recall_completeness,  # type: ignore[arg-type]
        turns=turns,  # 服务端统计覆写
        latency_ms=latency_ms,  # 服务端实测覆写
    ).model_dump()

    now = _utc_now()
    async with db.tx():
        cur = await db.execute(
            "UPDATE check_session SET result = :r, judge_signals = :js, judge_summary = :s, "
            "status = 'finished', finished_at = :now "
            "WHERE id = :cid AND user_id = :user_id AND status = 'running'",
            {
                "r": judge.result,
                "js": json.dumps(signals, ensure_ascii=False),
                "s": judge.judge_summary,
                "now": now,
                "cid": check_id,
            },
        )
        if cur.rowcount != 1:  # 并发窗口（恰被另一 complete/abort 收口）
            again = await _session_with_lp(check_id)
            if again["status"] == "finished":  # 规则 4 幂等面
                return _finished_body(again)
            raise AppError(ErrorCode.CHECK_ABORTED, details={"check_id": check_id})  # #27
        await emit_check_complete(
            {"check_id": check_id, "lp_id": row["lp_id"], "result": judge.result}
        )  # T-061 checks_done 账（同事务；mastered 同检随后再发判过钩子）
        if judge.result == "mastered":
            await update_lp_status(row["lp_id"], "已掌握")  # 状态机边 ⑥
            await emit_check_mastered(
                {"check_id": check_id, "lp_id": row["lp_id"], "lp_title": row["lp_title"]}
            )  # T-071/T-061/T-025 订阅（各跑一次）
            lp_status = "已掌握"
        else:
            await update_lp_status(row["lp_id"], "未学")  # 边 ④（AC-009-2 回流）
            lp_status = "未学"

    # T-062 rule 4：exp 成长账——学习 tx 已提交后补（学习/成长 tx 分离；
    # exp 失败仅记日志不连坐 mastered 状态，grant_mastered_exp 内部托底）。
    if lp_status == "已掌握":
        await grant_mastered_exp({"lp_id": row["lp_id"]})

    return {
        "check_id": check_id,
        "result": judge.result,
        "judge_signals": signals,
        "judge_summary": judge.judge_summary,
        "lp_status": lp_status,
    }


async def get_check(check_id: int) -> dict[str, Any]:
    """规则 5：GET 查询面（B19）；result/judge_signals 仅 finished 存在。"""
    row = await _session_with_lp(check_id)
    body: dict[str, Any] = {
        "check_id": row["id"],
        "lp_id": row["lp_id"],
        "mode": row["mode"],
        "mode_source": row["mode_source"],
        "status": row["status"],
        "started_at": row["started_at"],
    }
    if row["status"] == "finished":
        try:
            signals = json.loads(row["judge_signals"]) if row["judge_signals"] else None
        except json.JSONDecodeError:  # pragma: no cover
            signals = None
        body["result"] = row["result"]
        body["judge_signals"] = signals
    if row["status"] in ("finished", "aborted"):
        body["finished_at"] = row["finished_at"]  # aborted 亦记语义时间戳（T-055 rule 1）
    return body
