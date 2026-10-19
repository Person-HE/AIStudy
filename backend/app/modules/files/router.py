"""GET /files/{rel:path}（T-042 裁定：契约外 API 面 +1=55，登记台账）。

- 契约 §5 未列文件下载端点但 lesson.video/animation.file_url 需要可 GET 通道
  （验收「Range 206 可用」）；本端点承载 lesson_media/knowledge_doc 生成物与上传物。
- 守卫：db.filestore.resolve 拒 `..`（kn-traversal-guard 红线）；tenant 前缀段
  files/{uid}/ 必须等于当前请求身份（T-005 中间件 request.state.user_id）；
  非本人/非法路径统一 404 #2（不暴露存在性）。
- Range 请求由 FileResponse 原生承接（starlette ≥0.33：bytes={start}-{end} → 206）。
"""
from __future__ import annotations

from fastapi import APIRouter, Request
from starlette.responses import FileResponse

from app.core.filestore import resolve
from app.core.error_codes import ErrorCode
from app.core.errors import AppError

router = APIRouter(tags=["files"])


@router.get("/files/{rel:path}")
async def get_file(rel: str, request: Request) -> FileResponse:
    uid = getattr(request.state, "user_id", None)
    rel_norm = rel.replace("\\", "/").strip("/")
    parts = rel_norm.split("/")
    # tenant 前缀强制：files/{uid}/…（媒体/上传物的唯一落位口径）
    if (
        uid is None
        or len(parts) < 3
        or parts[0] != "files"
        or not parts[1].isdigit()
        or int(parts[1]) != uid
    ):
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"path": rel})
    try:
        physical = resolve(rel_norm)
    except ValueError:
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"path": rel}) from None
    if not physical.is_file():
        raise AppError(ErrorCode.RESOURCE_NOT_FOUND, details={"path": rel})
    return FileResponse(physical)
