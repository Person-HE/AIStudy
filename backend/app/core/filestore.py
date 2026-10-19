"""文件落盘与路径安全（T-032；flow §4、security §3「仅脱敏文件名落库」）。

- save_upload(user, data, ext)：存 data/files/{user}/{uuid}{ext}，返回相对路径
  `files/{user}/{uuid}{ext}`（DB file_path 口径，含 data/ 前缀由 resolve 反推）。
- resolve(rel)：物理路径 = DATA_DIR/rel；拒绝任何 `..` 段（路径穿越防线，T-036 落地测）。
- sanitize_title：文件名去目录段+控制字符+超长截断（脱敏原名，不落用户可控路径）。
- parse_multipart_file：手写单文件字段解析（python-multipart 环境虽有，此函数独立稳健，
  供 router 上传口径双保险）——boundary 切割，仅支持单文件字段。
"""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from app.config import settings

_CTRL = re.compile(r"[\x00-\x1f<>:\"/\\|?*]")
_MAX_TITLE = 200


def save_upload(user_id: int, data: bytes, ext: str) -> str:
    """写入一位用户的上传文件，返回 DB 相对路径（files/{user}/{uuid}{ext}）。"""
    ext = ext if ext.startswith(".") else f".{ext}"
    rel = f"files/{user_id}/{uuid.uuid4().hex}{ext}"
    target = resolve(rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return rel


def resolve(rel: str) -> Path:
    """相对路径 → 物理路径；`..` 段一律拒绝（防穿越）。"""
    if not rel or ".." in Path(rel).parts or rel.startswith(("/", "\\")):
        raise ValueError(f"非法文件路径: {rel!r}")
    return settings.data_dir / rel


def sanitize_title(original: str) -> str:
    """脱敏原名：去目录/控制字符、退化分隔线；空则无名文件占位；≤200 字。"""
    name = Path(original.replace("\\", "/")).name
    name = _CTRL.sub("_", name).strip(" ._")
    name = name[:_MAX_TITLE]
    return name or "未命名文件"


def parse_multipart_file(content_type: str, body: bytes) -> tuple[str, bytes]:
    """从 multipart/form-data 提取单文件字段（filename, data）；无文件字段→ValueError。"""
    m = re.search(r'boundary="?([^";]+)"?', content_type)
    if not m:
        raise ValueError("multipart 缺 boundary")
    boundary = b"--" + m.group(1).encode()
    for part in body.split(boundary):
        segment = part.strip(b"\r\n")
        if not segment or segment in (b"--", b"--"):
            continue
        head, _, data = segment.partition(b"\r\n\r\n")
        if not data:
            data = segment
            head = b""
        name_m = re.search(rb'filename="([^"]*)"', head)
        if name_m is None:
            continue  # 普通字段，跳过
        filename = name_m.group(1).decode("utf-8", "ignore")
        return filename, data
    raise ValueError("multipart 无文件字段")


__all__ = ["parse_multipart_file", "resolve", "sanitize_title", "save_upload"]
