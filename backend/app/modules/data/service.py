"""T-101 导出服务：流前 DB 探针 + 流段兜 #41 + 响应组装（marker/stream 细节归 core/exporter）。"""
from __future__ import annotations

from typing import AsyncIterator

from app.core import db
from app.core import exporter
from app.core.error_codes import ErrorCode
from app.core.errors import AppError
from fastapi.responses import StreamingResponse


async def export_probe() -> None:
    """200 开流前的可判失败预检：DB 不可读即 #41（流中断否则无从切状态码）。

    user 表为本体（无 user_id 列）——探测谓词取 `id = :user_id`（本位行命中）。
    """
    try:
        await db.q("SELECT id FROM user WHERE id = :user_id", {})
    except Exception as exc:  # noqa: BLE001 —— 统一收敛为契约 #41
        raise AppError(ErrorCode.EXPORT_FAILED, details={"phase": "probe"}) from exc


async def _guarded_stream() -> AsyncIterator[str]:
    try:
        async for chunk in exporter.iter_export_chunks():
            yield chunk
    except AppError:
        raise
    except Exception as exc:  # noqa: BLE001 —— 流段统一 #41（边界：截断）
        raise AppError(ErrorCode.EXPORT_FAILED, details={"phase": "stream"}) from exc


async def export_response() -> StreamingResponse:
    await export_probe()
    return StreamingResponse(
        _guarded_stream(),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{exporter.export_filename()}"'},
    )
