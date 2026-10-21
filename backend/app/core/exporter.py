"""T-101 数据导出核心：契约 §11 {schema_version, exported_at, tables:{…}} 流式生成。

- 全量 24 业务表每表全行（含软删行；行为事件/任务队列行照导——契约「全量」语义，
  security §5「导出全量 JSON」）；分页 python 生成器逐表逐页产出（rule 5：>50MB
  流式分块输出，不做内存整包拼接）。
- 隐私剥离（rule 4/B19）：user.device_fp 列不入导出（表内 0 其他隐私形字段——
  ai_call_log 无 prompt 全文列、密钥/cookie 属表外数据禁入）。
- 失败→AppError #41 EXPORT_FAILED（首块发出前可判定失败→标准 500 体；已开始
  流后中断=边界截断）。
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, AsyncIterator

from app.core import db
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

EXPORT_SCHEMA_VERSION = "aistudy-1.0"
EXPORT_PAGE_ROWS = 200  # 单页行数：页生成器口径，50MB+ 场景由多页分块走 (rule 5)
EXPORT_DATE_FMT = "%Y%m%d"

# 表序=0001_init.sql DDL 顺序（确定性导出键序）。
EXPORT_TABLES: tuple[str, ...] = (
    "user",
    "knowledge_base",
    "knowledge_doc",
    "knowledge_point",
    "learning_point",
    "check_session",
    "review_task",
    "behavior_event",
    "learning_record",
    "achievement",
    "diagnostic_result",
    "goal",
    "learning_path",
    "plan",
    "checklist_item",
    "checklist_item_lp",
    "ai_conversation",
    "notification",
    "user_setting",
    "lesson_media",
    "intervention_log",
    "push_subscription",
    "ai_call_log",
    "job_task",
)

# B19：导出行剥离 device_fp（用户指纹列为契约外隐私）。
_PRIVATE_ROW_KEYS = frozenset({"device_fp"})


def export_filename(rest_day: str | None = None) -> str:
    now = datetime.now(timezone.utc).strftime(EXPORT_DATE_FMT)
    return f"aistudy-export-{rest_day or now}.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _read_page(table: str, offset: int) -> list[dict[str, Any]]:
    """单表单页读取（页序=id 升序；无 id 列表按主键序）。测试 seam：失败用例打桩。

    user 表为本体（无 user_id 列）：租户谓词取 `id = :user_id`（本位行即整表）。
    """
    if table == "checklist_item_lp":  # 复合主键表（无 id 列）按主键序分页
        order_cols = "checklist_item_id, learning_point_id"
    else:
        order_cols = "id"
    tenant_pred = "id = :user_id" if table == "user" else "user_id = :user_id"
    rows = await db.q(
        f"SELECT * FROM {table} "
        f"WHERE {tenant_pred} ORDER BY {order_cols} "
        f"LIMIT {EXPORT_PAGE_ROWS} OFFSET :skip",
        {"skip": offset},
    )
    out: list[dict[str, Any]] = []
    for raw in rows:
        row = dict(raw)
        for key in _PRIVATE_ROW_KEYS:
            row.pop(key, None)
        out.append(row)
    return out


def _dump_header() -> str:
    return (
        "{{"
        '"schema_version":{},"exported_at":{},"tables":{{'
    ).format(
        json.dumps(EXPORT_SCHEMA_VERSION),
        json.dumps(_utc_now()),
    )


async def iter_export_chunks() -> AsyncIterator[str]:
    """逐表逐页产出 JSON 分块：头块 → 每表 '"name":[row,row]' → 尾块（非内存整包）。"""
    yield _dump_header()
    for idx, table in enumerate(EXPORT_TABLES):
        yield '"{}":['.format(table)
        first = True
        offset = 0
        while True:
            rows = await _read_page(table, offset)
            for row in rows:
                if not first:
                    yield ","
                yield json.dumps(row, ensure_ascii=False, separators=(",", ":"))
                first = False
            if len(rows) < EXPORT_PAGE_ROWS:
                break
            offset += EXPORT_PAGE_ROWS
        yield "]"
        if idx != len(EXPORT_TABLES) - 1:
            yield ","
    yield "}}"
    # 读写失败统一 #41（ops §6 导出错误码）：service 侧探针预判（流前）+ 流段 try/except
    # 兜 #41——DB 错误会自当前表分块阶段抛出（流中截断为边界语义，详见 service）。
