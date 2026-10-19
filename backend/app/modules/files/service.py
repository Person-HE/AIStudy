"""媒体/资料文件 URL 拼装（T-042 裁定 /api/v1/files 端点承载。契约外 API 面 +1=55，登记台账）。

file_url 形态 = "/api/v1/files/" + DB 相对路径
（lesson_media.file_path、knowledge_doc.file_path 均为 filestore.save_upload 口径
 `files/{user}/...`，GET lesson 的 video/animation.file_url 直接可作 <video>/<img> src）。
"""
from __future__ import annotations

FILE_API_PREFIX = "/api/v1/files"


def media_url(rel: str) -> str:
    """DB 相对路径 → HTTP 下载路径（file_url 口径唯一出处，前端不作二次拼接）。"""
    if not rel or rel.startswith("/"):
        raise ValueError(f"非法文件相对路径: {rel!r}")
    return f"{FILE_API_PREFIX}/{rel}"


__all__ = ["FILE_API_PREFIX", "media_url"]
