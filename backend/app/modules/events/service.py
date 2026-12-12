"""events service（T-081）：POST /events/batch 落库 + 服务端硬校验 + 介入回执。

规则映射（08-monitoring-domain.md T-081；契约 §9、security §3.1/§3.2）：
- rule 1：单批 ≤200（ops §2，EVENT_BATCH_MAX）→ 超过 413 #36；响应 202
  {accepted, dropped:[{index, reason}]}（逐条丢弃明细——软校验不入库、硬校验整批拒）。
- rule 2a：event_type ∈ 8 类（domain §2 表 CHECK 唯一权威——B5 修正）→ 非法整批 400 #35。
- rule 2b：meta 键白名单按 event_type 分键（shared/meta_whitelist.json 双端共享）；
  白名单外键=禁采（含禁键 value/text/input/keystroke/clipboard/password/content 大小写
  不敏感）→ 整批 400 #34 不部分采纳、不落任何行。
- rule 2c：ts 超出 now±1h → 该条丢弃计 dropped（不报错）。
- rule 2d：meta 值长度 >500 → 该条丢弃计 dropped（EVENT_META_VALUE_MAX）。
- rule 3：event_type=intervention 按 meta.intervention_id 回写 intervention_log.resolved=1
  （同事务）；无效 id 仅记日志忽略，不影响同批其余事件。
- rule 4：批量 tx 插入，写失败重试 1 次→仍失败上抛（500 通用路径）；batch_id 幂等
  （契约 §13：重复上报 accepted=0，24h 窗口 EVENT_DEDUP_WINDOW_S）。
- 全接口不触碰学习数据（监测红线 AI 永不收 behavior_event）。
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.config import constants as C
from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from app.modules.events.schema import BatchIn

logger = logging.getLogger("events")

REPO_ROOT = Path(__file__).resolve().parents[4]
WHITELIST_PATH = REPO_ROOT / "shared" / "meta_whitelist.json"

_ISO = "%Y-%m-%dT%H:%M:%SZ"

# domain-model §2 表 CHECK 唯一权威（8 类，B5 修正——无 lesson_read/answer_response 等旧类）。
EVENT_TYPES: frozenset[str] = frozenset(
    {
        "click",
        "dwell",
        "scroll",
        "page_view",
        "focus_loss",
        "focus_gain",
        "idle_tick",
        "intervention",
    }
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime(_ISO)


def _load_whitelist() -> tuple[dict[str, list[str]], frozenset[str]]:
    data = json.loads(WHITELIST_PATH.read_text(encoding="utf-8"))
    return data["allowed"], frozenset(k.lower() for k in data["forbidden_keys"])


ALLOWED_META, FORBIDDEN_KEYS = _load_whitelist()


def _check_batch_hard(body: BatchIn) -> None:
    """rule 1/2a/2b 硬校验：超批→#36；类型非法→#35；白名单外/禁键→#34（整批、不落行）。"""
    if len(body.events) > C.EVENT_BATCH_MAX:
        raise AppError(
            ErrorCode.EVENT_BATCH_TOO_LARGE,
            details={"count": len(body.events), "max": C.EVENT_BATCH_MAX},
        )
    for idx, ev in enumerate(body.events):
        if ev.event_type not in EVENT_TYPES:
            raise AppError(
                ErrorCode.EVENT_TYPE_INVALID,
                details={"index": idx, "event_type": ev.event_type},
            )
    for idx, ev in enumerate(body.events):
        allowed = ALLOWED_META.get(ev.event_type, [])
        for key in (ev.meta or {}):
            k = str(key)
            if k.lower() in FORBIDDEN_KEYS or k not in allowed:
                raise AppError(
                    ErrorCode.EVENT_META_FORBIDDEN,
                    details={"index": idx, "key": k, "event_type": ev.event_type},
                )


def _parse_ts(raw: str) -> datetime:
    """ISO ts 解析（Z/偏移均收；naive 视作 UTC）；解析失败抛 ValueError（调用方转丢弃）。"""
    ts = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts


def _select_kept(body: BatchIn) -> tuple[list[tuple[int, dict[str, Any], str]], list[dict[str, Any]]]:
    """rule 2c/2d 软校验：ts 窗口与 meta 值长度 → 逐条丢弃明细（服务端不信任前端）。"""
    now = datetime.now(timezone.utc)
    kept: list[tuple[int, dict[str, Any], str]] = []
    dropped: list[dict[str, Any]] = []
    for idx, ev in enumerate(body.events):
        try:
            ts_dt = _parse_ts(ev.ts)
        except ValueError:
            dropped.append({"index": idx, "reason": "ts_invalid"})
            continue
        if abs((now - ts_dt).total_seconds()) > C.EVENT_TS_WINDOW_S:  # rule 2c：now±1h
            dropped.append({"index": idx, "reason": "ts_out_of_window"})
            continue
        meta = ev.meta or {}
        if any(len(str(v)) > C.EVENT_META_VALUE_MAX for v in meta.values()):  # rule 2d
            dropped.append({"index": idx, "reason": "meta_value_too_long"})
            continue
        ts_norm = ts_dt.astimezone(timezone.utc).strftime(_ISO)
        kept.append((idx, {"meta": {k: v for k, v in meta.items()}, "page_path": ev.page_path}, ts_norm))
    return kept, dropped


def _event_type_at(body: BatchIn, idx: int) -> str:
    return body.events[idx].event_type  # kept 下标与原批一一对应


async def _update_intervention_receipts(kept: list[tuple[int, dict[str, Any], str]], body: BatchIn) -> None:
    """rule 3：intervention 回执（同事务内调用）——meta.intervention_id → resolved=1。

    无效 id（不存在/跨用户/已删）仅记日志忽略，不报错、不影响同批其余事件。
    """
    for idx, meta_blob, _ts in kept:
        if _event_type_at(body, idx) != "intervention":
            continue
        iid = (meta_blob.get("meta") or {}).get("intervention_id")
        if not isinstance(iid, int):
            logger.info("intervention 回执缺有效 intervention_id：index=%s", idx)
            continue
        cur = await db.execute(
            "UPDATE intervention_log SET resolved = 1 "
            "WHERE id = :iid AND user_id = :user_id AND deleted_at IS NULL",
            {"iid": iid},
        )
        if cur.rowcount == 0:
            logger.info("intervention_id 无效已忽略：index=%s iid=%s", idx, iid)


async def submit_batch(body: BatchIn) -> dict[str, Any]:
    """T-081 全量：硬校验→软校验→幂等→批量 tx 落库→回执回写。"""
    _check_batch_hard(body)  # #36/#35/#34 整批拒绝（先于任何写入）
    kept, dropped = _select_kept(body)  # 逐条丢弃明细

    # rule 4 batch_id 幂等：同 batch_id（本用户）24h 窗口内已受理 → accepted=0
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=C.EVENT_DEDUP_WINDOW_S)).strftime(_ISO)
    seen = await db.scalar(
        "SELECT COUNT(*) FROM behavior_event "
        "WHERE batch_id = :batch_id AND user_id = :user_id AND ts >= :cutoff",
        {"batch_id": body.batch_id, "cutoff": cutoff},
    )
    if seen:
        return {"accepted": 0, "dropped": []}

    rows = [
        (ev["page_path"], _event_type_at(body, idx), ts, json.dumps(ev["meta"], ensure_ascii=False))
        for idx, ev, ts in kept
    ]
    accepted = 0
    for attempt in (1, 2):  # rule 4：写失败重试 1 次，再失败上抛（500 通用路径）
        try:
            async with db.tx():
                for page_path, etype, ts, meta_json in rows:
                    await db.execute(
                        "INSERT INTO behavior_event (user_id, event_type, page_path, ts, meta, batch_id) "
                        "VALUES (:user_id, :etype, :path, :ts, :meta, :batch_id)",
                        {
                            "etype": etype,
                            "path": page_path,
                            "ts": ts,
                            "meta": meta_json,
                            "batch_id": body.batch_id,
                        },
                    )
                await _update_intervention_receipts(kept, body)
            accepted = len(rows)
            break
        except AppError:
            raise
        except Exception:
            if attempt == 2:
                raise
    return {"accepted": accepted, "dropped": dropped}


# --------------------------------------------------------------------------- #
# S1 聚合读口（learner 域承接）：constitution 一.14——learner 禁直查 behavior_event，
# 窗口行为聚合读经本函数唯一入口（只读单查询，一.1；租户过滤由 data 层注入，一.2）。
# --------------------------------------------------------------------------- #

_READ_WINDOW_MAX_MIN = 24 * 60


async def read_recent_events(minutes: int) -> list[dict[str, Any]]:
    """近 N 分钟行为行（ts 升序；meta 解析为 dict，坏 JSON 记空）。

    minutes 越界收口 [1, 1440]（调用方 Query 已先行约束，此处防御性收口）。
    返回聚合数值面（event_type/page_path/ts/meta 白名单键），不含任何正文内容
    （meta 白名单键面 security §3.1，mon-meta-whitelist-single 单源承接不变）。
    """
    window = max(1, min(int(minutes), _READ_WINDOW_MAX_MIN))
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=window)).strftime(_ISO)
    rows = await db.q(
        "SELECT event_type, page_path, ts, meta FROM behavior_event "
        "WHERE user_id = :user_id AND ts >= :cutoff ORDER BY ts ASC",
        {"cutoff": cutoff},
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        meta: dict[str, Any] = {}
        if r["meta"]:
            try:
                parsed = json.loads(r["meta"])
                if isinstance(parsed, dict):
                    meta = parsed
            except (TypeError, ValueError):
                meta = {}
        out.append(
            {"event_type": r["event_type"], "page_path": r["page_path"], "ts": r["ts"], "meta": meta}
        )
    return out
