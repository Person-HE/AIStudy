"""core/notify（T-091 规则 1/4）：通用写入服务 notify()，被钩子/job 调用。

- channel ∈ {inapp, webpush}（domain-model §2 CHECK；非 type 枚举，B4）：常规通知
  以站内铃铛为主通道落 channel='inapp'；channel='webpush' 为 Push 专属行（如
  /push/test 自检行）；push 辅路补投由 notice_dispatch 的 push 步（T-092→T-093 供）。
- status 默认 'unread'（CHECK unread/read/pushed/failed）。
- biz_ref = JSON {type, id}（1b：紧凑序列化落列；T-095 跳转：review→/review、
  media→/learn/{lp_id}、decompose→/plan）。
- 同 biz_ref 未读去重（1c：先查后写；窗口 24h——biz_ref 相同、read_at IS NULL、
  created_at 最近 24h 内已有行 → 不加行，返回既有 id）。
- 每日上限闸（T-092 rule 2c）仅作用于 notice_dispatch 自产督学窗口通知；本函数不做
  上限检查（到期复习「即时 1 条」语义优先，D3 口径登记见 REGISTRY 台账）。

钩子/job 接线（rule 4）：
- on_review_due 由 modules/notifications/service.py 订阅（T-072 dispatch 事务内触发，
  notify 沿调用方连接写行，同事务落账）。
- decompose done/failed 与媒体完成（gen_text/gen_video/gen_animation）由 jobs/worker
  在标记终态处调 notify_job_outcome()（job 级事件，非事务钩子）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core import db

CHANNELS = frozenset({"inapp", "webpush"})
DEDUP_WINDOW_S = 24 * 3600  # 1c：去重窗口 24h
NOTIFY_JOB_DONE_TYPES = frozenset({"decompose", "gen_text", "gen_video", "gen_animation"})
NOTIFY_JOB_FAIL_TYPES = frozenset({"decompose"})  # failed 仅 decomposition 通知（rule 4b）

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


def _serialize_biz_ref(biz_ref: dict[str, Any] | None) -> str | None:
    """biz_ref 紧凑 JSON（键序稳定 type→id）；空传 None（通知可无跳转引用）。"""
    if biz_ref is None:
        return None
    return json.dumps(
        {"type": biz_ref["type"], "id": int(biz_ref["id"])},
        ensure_ascii=False,
        separators=(",", ":"),
    )


async def notify(
    channel: str,
    title: str,
    body: str,
    biz_ref: dict[str, Any] | None = None,
) -> int | None:
    """写入一条通知（status='unread'）；同 biz_ref 24h 内存在未读 → 不加行。

    返回 notification_id；去重命中返回既有行 id（语义：调用方视角『有一条』）。
    channel 非法为编程错误，直接拒绝（避免 sql CHECK 报错变 500）。
    """
    if channel not in CHANNELS:
        raise ValueError(f"notify channel 非法: {channel!r}（允许 {sorted(CHANNELS)}）")
    now = datetime.now(timezone.utc)
    ref_json = _serialize_biz_ref(biz_ref)
    if ref_json is not None:
        since = (now - timedelta(seconds=DEDUP_WINDOW_S)).strftime(_ISO)
        hit = await db.q_one(
            "SELECT id FROM notification "
            "WHERE user_id = :user_id AND biz_ref = :ref AND read_at IS NULL "
            "AND deleted_at IS NULL AND created_at >= :since ORDER BY id LIMIT 1",
            {"ref": ref_json, "since": since},
        )
        if hit is not None:
            return int(hit["id"])
    cur = await db.execute(
        "INSERT INTO notification (user_id, channel, title, body, status, biz_ref, created_at) "
        "VALUES (:user_id, :channel, :title, :body, 'unread', :ref, :now)",
        {"channel": channel, "title": title, "body": body, "ref": ref_json, "now": _utc_now()},
    )
    return int(cur.lastrowid)


# --------------------------------------------------------------------------- #
# job 终态接线（rule 4b/4c：decompose done/failed、媒体完成）
# --------------------------------------------------------------------------- #

_MEDIA_LABEL = {"gen_text": ("讲解原文就绪", "打开学习页即可查看"), "gen_video": ("讲解视频就绪", "打开学习页即可播放"), "gen_animation": ("讲解动画就绪", "打开学习页即可播放")}


async def notify_job_outcome(jtype: str, payload: Any, *, failed: bool) -> int | None:
    """job 终态 → 通知：decompose done/failed、gen_text/gen_video/gen_animation done。

    - decompose：biz_ref={type:"decompose", id:goal_id}（/plan）；
    - 媒体：biz_ref={type:"media", id:lp_id}（/learn/{lp_id}）。
    非接线类型直接返回（worker 对全部 job 通用调用，白名单过滤）。
    """
    if not failed and jtype not in NOTIFY_JOB_DONE_TYPES:
        return
    if failed and jtype not in NOTIFY_JOB_FAIL_TYPES:
        return
    p = dict(payload) if isinstance(payload, dict) else {}
    if jtype == "decompose":
        goal_id = int(p.get("goal_id", 0))
        row = await db.q_one(
            "SELECT id, description FROM goal "
            "WHERE id = :gid AND user_id = :user_id AND deleted_at IS NULL",
            {"gid": goal_id},
        )
        desc = str(row["description"]) if row else "目标"
        if failed:
            return await notify(
                "inapp", "计划生成失败，可点重试",
                f"《{desc[:50]}》的重试入口在计划页",
                {"type": "decompose", "id": goal_id},
            )
        return await notify(
            "inapp", "计划生成好了",
            f"《{desc[:50]}》已拆好，今天从第一个小点开始",
            {"type": "decompose", "id": goal_id},
        )
    lp_id = int(p.get("lp_id", 0))
    row = await db.q_one(
        "SELECT id, title FROM learning_point "
        "WHERE id = :lid AND user_id = :user_id AND deleted_at IS NULL",
        {"lid": lp_id},
    )
    title = str(row["title"]) if row else "小点"
    label, body = _MEDIA_LABEL[jtype]
    return await notify(
        "inapp", f"《{title[:40]}》{label}", body, {"type": "media", "id": lp_id}
    )


__all__ = ["CHANNELS", "DEDUP_WINDOW_S", "NOTIFY_JOB_DONE_TYPES", "NOTIFY_JOB_FAIL_TYPES",
           "notify", "notify_job_outcome"]
